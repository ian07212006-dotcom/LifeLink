import os

views_path = 'frontend/accounts/views.py'
with open(views_path, 'r', encoding='utf-8') as f:
    views_code = f.read()

# Make sure imports are present
new_imports = '''from datetime import timedelta
import json
import logging
import secrets

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import AccountProfile, PasswordResetCode

logger = logging.getLogger(__name__)
'''

# Replace the top imports
old_top = '''from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render'''

if old_top in views_code:
    views_code = views_code.replace(old_top, new_imports)
elif 'from accounts.models import' not in views_code:
    views_code = new_imports + '\n' + views_code

# Update login_page context to include reset_success
old_context = """    context = {
        'registered': bool(request.GET.get('registered')),
        'error': '',
        'username': '',
    }"""

new_context = """    context = {
        'registered': bool(request.GET.get('registered')),
        'reset_success': bool(request.GET.get('reset')),
        'error': '',
        'username': '',
    }"""

if old_context in views_code:
    views_code = views_code.replace(old_context, new_context)

# Append change_password_page and api_send_reset_code
functions_to_add = '''

def change_password_page(request):
    """Figma Change Password page: user enters registered email, new password, and 6-digit code."""
    context = {
        'error': '',
        'success': '',
        'email': '',
    }

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        new_password = request.POST.get('new_password', '')
        confirm_password = request.POST.get('confirm_password', '')
        code = request.POST.get('code', '').strip()

        context['email'] = email

        if not email or not new_password or not confirm_password or not code:
            context['error'] = 'All fields are required.'
            return render(request, 'accounts/change_password.html', context)

        if new_password != confirm_password:
            context['error'] = 'Passwords do not match.'
            return render(request, 'accounts/change_password.html', context)

        if len(new_password) < 8:
            context['error'] = 'Password must be at least 8 characters long.'
            return render(request, 'accounts/change_password.html', context)

        if not code.isdigit() or len(code) != 6:
            context['error'] = 'Please enter a valid 6-digit verification code.'
            return render(request, 'accounts/change_password.html', context)

        # Lookup user (must be Donor or Requester)
        User = get_user_model()
        user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
        if not user or not hasattr(user, 'account_profile') or user.account_profile.role not in ('donor', 'requester'):
            context['error'] = 'Invalid email or verification code.'
            return render(request, 'accounts/change_password.html', context)

        # Lookup latest active verification code
        reset_entry = PasswordResetCode.objects.filter(email=email, is_used=False).order_by('-created_at').first()
        if not reset_entry:
            context['error'] = "No active verification code found. Please click 'Get Code' to request one."
            return render(request, 'accounts/change_password.html', context)

        # Check expiration
        if reset_entry.expires_at < timezone.now():
            reset_entry.is_used = True
            reset_entry.save(update_fields=['is_used'])
            context['error'] = 'Verification code has expired. Please request a new one.'
            return render(request, 'accounts/change_password.html', context)

        # Check maximum attempts (limit to 5)
        reset_entry.attempts += 1
        if reset_entry.attempts > 5:
            reset_entry.is_used = True
            reset_entry.save(update_fields=['attempts', 'is_used'])
            context['error'] = 'Too many failed attempts. Please request a new code.'
            return render(request, 'accounts/change_password.html', context)
        reset_entry.save(update_fields=['attempts'])

        # Verify code hash
        if not check_password(code, reset_entry.code_hash):
            context['error'] = 'Invalid verification code. Please check your email and try again.'
            return render(request, 'accounts/change_password.html', context)

        # Valid code! Mark as used and invalidate all active codes for this email
        reset_entry.is_used = True
        reset_entry.save(update_fields=['is_used'])
        PasswordResetCode.objects.filter(email=email, is_used=False).update(is_used=True)

        # Update user's password securely
        user.set_password(new_password)
        user.save()

        # Redirect to login with reset=1 parameter
        return redirect('/login/?reset=1')

    return render(request, 'accounts/change_password.html', context)


@require_POST
def api_send_reset_code(request):
    """Generate a secure 6-digit verification code and send via Gmail SMTP."""
    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8'))
            email = data.get('email', '').strip().lower()
        else:
            email = request.POST.get('email', '').strip().lower()
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid request body.'}, status=400)

    if not email:
        return JsonResponse({'success': False, 'error': 'Email address is required.'}, status=400)

    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({'success': False, 'error': 'Please enter a valid email address.'}, status=400)

    # 60-second cooldown rate limiting
    cooldown_cutoff = timezone.now() - timedelta(seconds=60)
    recent_request = PasswordResetCode.objects.filter(email=email, created_at__gte=cooldown_cutoff).first()
    if recent_request:
        elapsed = (timezone.now() - recent_request.created_at).total_seconds()
        remaining = max(1, int(60 - elapsed))
        return JsonResponse({
            'success': False,
            'error': f'Please wait {remaining} seconds before requesting another code.',
            'cooldown': remaining,
        }, status=429)

    # Find matching Donor or Requester account
    User = get_user_model()
    user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()

    # Security: Do NOT expose whether an email address is registered.
    # Return generic success message if account doesn't exist or is an admin
    if not user or not hasattr(user, 'account_profile') or user.account_profile.role not in ('donor', 'requester'):
        return JsonResponse({
            'success': True,
            'message': "If an account exists for this email, a verification code will be sent.",
        })

    # Invalidate previous unused codes for this email
    PasswordResetCode.objects.filter(email=email, is_used=False).update(is_used=True)

    # Generate cryptographically secure 6-digit code
    code = f"{secrets.randbelow(900000) + 100000}"

    # Store hashed code in DB with 10-minute expiry
    expires_at = timezone.now() + timedelta(minutes=10)
    PasswordResetCode.objects.create(
        email=email,
        code_hash=make_password(code),
        expires_at=expires_at,
    )

    # Send real email via Gmail SMTP
    subject = "LifeLink - Password Reset Verification Code"
    recipient_name = user.first_name or (user.account_profile.full_name if hasattr(user, 'account_profile') else '') or user.username
    body = (
        f"Hello {recipient_name},\\n\\n"
        f"You requested a verification code to reset your LifeLink password.\\n\\n"
        f"Your 6-digit verification code is:\\n\\n"
        f"    {code}\\n\\n"
        f"This code is valid for 10 minutes.\\n\\n"
        f"If you did not request this, please disregard this email or contact support.\\n\\n"
        f"Best regards,\\n"
        f"The LifeLink Team"
    )

    try:
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'cuasitojahred0610@gmail.com')
        send_mail(
            subject=subject,
            message=body,
            from_email=from_email,
            recipient_list=[user.email or email],
            fail_silently=False,
        )
    except Exception as e:
        logger.exception("Failed to send password reset code email: %s", e)
        return JsonResponse({
            'success': False,
            'error': 'Failed to send verification email. Please check SMTP settings or try again later.',
        }, status=500)

    return JsonResponse({
        'success': True,
        'message': "We've sent a 6 Digit Code through your E-mail.",
    })
'''

if 'def change_password_page' not in views_code:
    views_code += functions_to_add

with open(views_path, 'w', encoding='utf-8') as f:
    f.write(views_code)

print("Updated views.py successfully.")

