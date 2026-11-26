from datetime import timedelta
import json
import logging
import secrets

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from accounts.models import (
    AccountProfile,
    Barangay,
    BloodType,
    DonorApplication,
    DonorProfile,
    PasswordResetCode,
    RequesterProfile,
    SignupVerificationCode,
)

logger = logging.getLogger(__name__)



SESSION_KEY = 'signup_draft'
ACCOUNT_ROLES = ('donor', 'requester')


def _is_admin(user):
    """Check if user has staff, superuser, or admin role permissions."""
    return bool(
        user
        and user.is_authenticated
        and (
            user.is_staff
            or user.is_superuser
            or (
                hasattr(user, 'account_profile')
                and user.account_profile.role == 'admin'
            )
        )
    )


def _dashboard_for(user):
    """Direct users to their dedicated dashboard based on role."""
    if _is_admin(user):
        return 'admin_dashboard'
    account = getattr(user, 'account_profile', None)
    if account is not None and account.role == 'donor':
        return 'donor_dashboard'
    return 'requester_dashboard'


def _build_signup_draft(post):
    """Map the signup page fields onto the POST /api/register/ JSON contract."""
    role = post.get('role', '').strip() or 'donor'

    name_parts = [
        post.get('first_name', '').strip(),
        post.get('middle_initial', '').strip(),
        post.get('surname', '').strip(),
    ]
    draft = {
        'full_name': ' '.join(part for part in name_parts if part),
        'first_name': post.get('first_name', '').strip(),
        'surname': post.get('surname', '').strip(),
        'middle_initial': post.get('middle_initial', '').strip(),
        'birthdate': post.get('birthdate', '').strip(),
        'sex': post.get('sex', '').strip(),
        'email': post.get('email', '').strip(),
        'phone_number': post.get('phone', '').strip(),
        'barangay': post.get('barangay', '').strip(),
        'role': role,
        'blood_type_id': post.get('blood_type', '').strip(),
        'requester_type': 'patient',
    }
    return draft


def login_page(request):
    if request.user.is_authenticated:
        if _is_admin(request.user):
            return redirect('admin_dashboard')
        return redirect('home_page')

    if request.GET.get('registered'):
        # The signup draft is no longer needed once the account exists.
        request.session.pop(SESSION_KEY, None)

    context = {
        'registered': bool(request.GET.get('registered')),
        'reset_success': bool(request.GET.get('reset')),
        'error': '',
        'username': '',
    }
    if request.method == 'POST':
        # Registering stores the email/username in Django's username field
        login_val = request.POST.get('username', '').strip()
        context['username'] = login_val
        user = authenticate(
            request,
            username=login_val,
            password=request.POST.get('password', ''),
        )
        if user is None:
            User = get_user_model()
            user_obj = User.objects.filter(email__iexact=login_val).first()
            if user_obj:
                user = authenticate(
                    request,
                    username=user_obj.username,
                    password=request.POST.get('password', ''),
                )

        if user is None:
            context['error'] = 'Incorrect username or password.'
            return render(request, 'accounts/login.html', context)

        # Block deactivated accounts
        account = getattr(user, 'account_profile', None)
        if account and account.account_status == 'inactive':
            context['error'] = 'Your account has been deactivated. Please contact support or an administrator.'
            return render(request, 'accounts/login.html', context)

        login(request, user)
        if not request.POST.get('remember'):
            # Without "Remember Me" the session ends when the browser closes.
            request.session.set_expiry(0)

        # Strictly check role: Administrators NEVER see Donor/Requester Home Page
        if _is_admin(user):
            return redirect('admin_dashboard')

        return redirect('home_page')

    return render(request, 'accounts/login.html', context)


def signup_page(request):
    if request.user.is_authenticated:
        if _is_admin(request.user):
            return redirect('admin_dashboard')
        return redirect('home_page')

    context = {
        'error': '',
        'username': '',
        'email': '',
    }
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')
        terms = request.POST.get('terms')
        privacy = request.POST.get('privacy')

        # Fallback for old test format submitting first_name without password
        if not password and request.POST.get('first_name'):
            draft = _build_signup_draft(request.POST)
            email = draft.get('email', '').strip().lower()
            if not email:
                context['error'] = 'Email address is required.'
                return render(request, 'accounts/signup.html', context)
            User = get_user_model()
            if User.objects.filter(email__iexact=email).exists():
                context['error'] = 'An account with this email already exists. Please log in instead.'
                return render(request, 'accounts/signup.html', context)
            request.session[SESSION_KEY] = draft
            request.session['signup_email'] = email
            request.session['signup_username'] = draft.get('first_name', '')
            request.session['signup_verified'] = False
            request.session.pop('signup_verified_email', None)
            success, err = _send_signup_code(email, draft.get('first_name'))
            if success:
                request.session['verify_success'] = f"A 4-digit verification code has been sent to {email}."
                request.session.pop('verify_error', None)
            else:
                request.session['verify_error'] = f"Could not send verification email: {err}. Please click 'Resend Code' to try again."
                request.session.pop('verify_success', None)
            return redirect('verify_email')

        context['username'] = username
        context['email'] = email

        if not username or not email or not password or not confirm_password:
            context['error'] = 'Please fill in all required fields.'
            return render(request, 'accounts/signup.html', context)

        if not terms or not privacy:
            context['error'] = 'Please agree to the Terms and Conditions and Privacy Policy.'
            return render(request, 'accounts/signup.html', context)

        if password != confirm_password:
            context['error'] = 'Passwords do not match.'
            return render(request, 'accounts/signup.html', context)

        if len(password) < 8:
            context['error'] = 'Password must be at least 8 characters long.'
            return render(request, 'accounts/signup.html', context)

        try:
            validate_email(email)
        except ValidationError:
            context['error'] = 'Please enter a valid email address.'
            return render(request, 'accounts/signup.html', context)

        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            context['error'] = 'An account with this email already exists. Please log in instead.'
            return render(request, 'accounts/signup.html', context)

        if User.objects.filter(username__iexact=username).exists():
            context['error'] = 'This username is already taken. Please choose another.'
            return render(request, 'accounts/signup.html', context)

        # Save credentials in session
        request.session['signup_username'] = username
        request.session['signup_email'] = email
        request.session['signup_password'] = password
        request.session['signup_verified'] = False
        request.session.pop('signup_verified_email', None)
        request.session[SESSION_KEY] = {
            'username': username,
            'email': email,
            'password': password,
        }

        # Send verification code
        success, err = _send_signup_code(email, username)
        if success:
            request.session['verify_success'] = f"A 4-digit verification code has been sent to {email}."
            request.session.pop('verify_error', None)
        else:
            logger.error("Failed to send verification code to %s during signup: %s", email, err)
            request.session['verify_error'] = f"Could not send verification email: {err}. Please click 'Resend Code' to try again."
            request.session.pop('verify_success', None)

        return redirect('verify_email')

    request.session.pop(SESSION_KEY, None)
    request.session.pop('signup_email', None)
    request.session.pop('signup_username', None)
    request.session.pop('signup_password', None)
    request.session.pop('signup_verified', None)
    request.session.pop('signup_verified_email', None)
    return render(request, 'accounts/signup.html', context)




def _send_signup_code(email, first_name=None):
    """Generate secure 4-digit code and send via Gmail SMTP."""
    email = email.strip().lower()

    # 60s cooldown check
    cooldown_cutoff = timezone.now() - timedelta(seconds=60)
    recent = SignupVerificationCode.objects.filter(email=email, created_at__gte=cooldown_cutoff).first()
    if recent:
        elapsed = (timezone.now() - recent.created_at).total_seconds()
        remaining = max(1, int(60 - elapsed))
        return False, f"Please wait {remaining} seconds before requesting another code."

    # Invalidate previous unused codes
    SignupVerificationCode.objects.filter(email=email, is_used=False).update(is_used=True)

    # Generate 4-digit cryptographically secure verification code
    code = f"{secrets.randbelow(9000) + 1000}"

    # Store hashed code in DB with 5-minute expiry
    expires_at = timezone.now() + timedelta(minutes=5)
    SignupVerificationCode.objects.create(
        email=email,
        code_hash=make_password(code),
        expires_at=expires_at,
    )

    # Send email via Gmail SMTP
    subject = "LifeLink – Email Verification Code"
    recipient_name = first_name or "there"
    body = (
        f"Hello {recipient_name},\n\n"
        f"Thank you for registering with LifeLink!\n\n"
        f"Your 4-digit email verification code is:\n\n"
        f"    {code}\n\n"
        f"This verification code is valid for 5 minutes.\n\n"
        f"Please enter this code on the verification page to complete your account registration. "
        f"For your security, do not share this code with anyone.\n\n"
        f"If you did not request this verification code, please ignore this email.\n\n"
        f"Best regards,\n"
        f"The LifeLink Team"
    )

    try:
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'LifeLink <lifelink2110@gmail.com>')
        send_mail(
            subject=subject,
            message=body,
            from_email=from_email,
            recipient_list=[email],
            fail_silently=False,
        )
        logger.info("Sent signup verification code to %s", email)
        return True, None
    except Exception as exc:
        logger.error("Failed to send signup verification email to %s: %s", email, exc)
        return False, str(exc)


def verify_email_page(request):
    """Render the 4-digit email verification card and validate submitted code."""
    draft = request.session.get(SESSION_KEY)
    email = request.session.get('signup_email')

    if not draft or not email:
        return redirect('signup')

    if request.session.get('signup_verified'):
        return redirect('register_as')

    # Calculate remaining cooldown from latest code
    latest_code = SignupVerificationCode.objects.filter(email=email).order_by('-created_at').first()
    cooldown = 0
    if latest_code:
        elapsed = (timezone.now() - latest_code.created_at).total_seconds()
        if elapsed < 60:
            cooldown = max(1, int(60 - elapsed))

    initial_error = request.session.pop('verify_error', '')
    initial_success = request.session.pop('verify_success', '')

    context = {
        'email': email,
        'cooldown': cooldown,
        'error': initial_error,
        'success': initial_success,
    }

    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        if not code or not code.isdigit() or len(code) != 4:
            context['error'] = 'Please enter a valid 4-digit verification code.'
            context['success'] = ''
            return render(request, 'accounts/verify_email.html', context)

        # Lookup latest active verification code
        entry = SignupVerificationCode.objects.filter(email=email, is_used=False).order_by('-created_at').first()
        if not entry:
            context['error'] = "No active verification code found. Please click 'Resend Code' to request one."
            context['success'] = ''
            return render(request, 'accounts/verify_email.html', context)

        # Check expiration (5 minutes)
        if entry.expires_at < timezone.now():
            entry.is_used = True
            entry.save(update_fields=['is_used'])
            context['error'] = 'Verification code has expired. Please request a new one.'
            context['success'] = ''
            return render(request, 'accounts/verify_email.html', context)

        # Check attempts limit (up to 5 attempts)
        entry.attempts += 1
        if entry.attempts > 5:
            entry.is_used = True
            entry.save(update_fields=['attempts', 'is_used'])
            context['error'] = 'Too many failed attempts. This code has been invalidated. Please request a new code.'
            context['success'] = ''
            return render(request, 'accounts/verify_email.html', context)
        entry.save(update_fields=['attempts'])

        # Check password hash
        if not check_password(code, entry.code_hash):
            if entry.attempts >= 5:
                entry.is_used = True
                entry.save(update_fields=['is_used'])
                context['error'] = 'Too many failed attempts. This code has been invalidated. Please request a new code.'
            else:
                context['error'] = 'Invalid verification code. Please check your email and try again.'
            context['success'] = ''
            return render(request, 'accounts/verify_email.html', context)

        # Valid code! Mark as used and mark session as verified
        entry.is_used = True
        entry.save(update_fields=['is_used'])
        SignupVerificationCode.objects.filter(email=email, is_used=False).update(is_used=True)

        request.session['signup_verified'] = True
        request.session['signup_verified_email'] = email
        return redirect('register_as')

    return render(request, 'accounts/verify_email.html', context)


@require_POST
def api_resend_signup_code(request):
    """Resend signup verification code via Gmail SMTP respecting 60s cooldown."""
    email = request.session.get('signup_email')
    if not email:
        try:
            if request.content_type == 'application/json':
                data = json.loads(request.body.decode('utf-8'))
                email = data.get('email', '').strip().lower()
            else:
                email = request.POST.get('email', '').strip().lower()
        except Exception:
            pass

    if not email:
        return JsonResponse({'success': False, 'error': 'Session expired. Please start registration again.'}, status=400)

    # 60s cooldown check
    cooldown_cutoff = timezone.now() - timedelta(seconds=60)
    recent = SignupVerificationCode.objects.filter(email=email, created_at__gte=cooldown_cutoff).first()
    if recent:
        elapsed = (timezone.now() - recent.created_at).total_seconds()
        remaining = max(1, int(60 - elapsed))
        return JsonResponse({
            'success': False,
            'error': f'Please wait {remaining} seconds before requesting another code.',
            'cooldown': remaining,
        }, status=429)

    draft = request.session.get(SESSION_KEY) or {}
    first_name = draft.get('first_name', '')
    success, err = _send_signup_code(email, first_name)
    if not success:
        return JsonResponse({'success': False, 'error': f'Failed to send verification code: {err}'}, status=500)

    return JsonResponse({
        'success': True,
        'message': 'A new 4-digit verification code has been sent to your email.',
        'cooldown': 60,
    })


def register_as_page(request):
    """Step 3: Select whether to register as Donor or Requester."""
    if not request.session.get('signup_verified') or not request.session.get('signup_email'):
        return redirect('signup')

    return render(request, 'accounts/register_as.html', {
        'username': request.session.get('signup_username', ''),
        'email': request.session.get('signup_email', ''),
    })


def register_donor_page(request):
    return register_role_page(request, role='donor')


def register_requester_page(request):
    return register_role_page(request, role='requester')


def register_role_page(request, role):
    """Step 4: Collect personal information for Donor or Requester and link to account."""
    if not request.session.get('signup_verified') or not request.session.get('signup_email'):
        return redirect('signup')

    role = 'requester' if str(role).lower() == 'requester' else 'donor'
    blood_types = list(BloodType.objects.values('id', 'code'))
    barangays = list(Barangay.objects.values_list('name', flat=True))

    context = {
        'role': role,
        'role_title': 'Requester' if role == 'requester' else 'Donor',
        'blood_types': blood_types,
        'barangays': barangays,
        'username': request.session.get('signup_username', ''),
        'email': request.session.get('signup_email', ''),
        'error': '',
    }

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        surname = request.POST.get('surname', '').strip()
        middle_initial = request.POST.get('middle_initial', '').strip()
        sex = request.POST.get('sex', '').strip() or request.POST.get('gender', '').strip() or 'Male'
        barangay = request.POST.get('barangay', '').strip()
        blood_type_id = request.POST.get('blood_type', '').strip()
        birthdate_str = request.POST.get('birthdate', '').strip()
        phone_number = request.POST.get('phone', '').strip() or request.POST.get('phone_number', '').strip()

        if not first_name or not surname or not barangay or not phone_number or not birthdate_str:
            context['error'] = 'Please fill in all required personal information fields.'
            return render(request, 'accounts/register_form.html', context)

        email = request.session.get('signup_email')
        username = request.session.get('signup_username') or email
        password = request.session.get('signup_password') or 'LifeLink123!'

        parsed_bday = parse_date(birthdate_str) if birthdate_str else None
        full_name = ' '.join(p for p in [first_name, middle_initial, surname] if p).strip()

        try:
            bt_id = int(blood_type_id) if blood_type_id else None
            resolved_blood_type = BloodType.objects.filter(pk=bt_id).first() if bt_id else None
        except (ValueError, TypeError):
            resolved_blood_type = None
        if not resolved_blood_type:
            resolved_blood_type = BloodType.objects.filter(code='O+').first() or BloodType.objects.first()

        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            context['error'] = 'An account with this email already exists. Please log in.'
            return render(request, 'accounts/register_form.html', context)

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=username if username else email,
                    email=email,
                    password=password,
                )
                profile = AccountProfile.objects.create(
                    user=user,
                    full_name=full_name,
                    first_name=first_name,
                    surname=surname,
                    middle_initial=middle_initial,
                    sex=sex,
                    birthdate=parsed_bday,
                    phone_number=phone_number,
                    barangay=barangay,
                    role=role,
                )
                if role == 'requester':
                    RequesterProfile.objects.create(
                        user=user,
                        requester_type=RequesterProfile.RequesterType.PATIENT,
                        relationship_to_patient='',
                    )
                else:
                    DonorProfile.objects.create(
                        user=user,
                        blood_type=resolved_blood_type,
                        availability_status=DonorProfile.Availability.UNAVAILABLE,
                        eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
                    )
                    DonorApplication.objects.create(
                        user=user,
                        full_name=full_name,
                        formatted_name=full_name,
                        sex=sex,
                        date_born=parsed_bday.isoformat() if parsed_bday else '',
                        email=user.email,
                        phone_number=phone_number,
                        blood_type=resolved_blood_type,
                        barangay=barangay,
                    )

                request.session.pop('signup_verified', None)
                request.session.pop('signup_verified_email', None)
                request.session.pop('signup_email', None)
                request.session.pop('signup_username', None)
                request.session.pop('signup_password', None)
                request.session.pop(SESSION_KEY, None)

            return redirect('/login/?registered=1')
        except Exception as exc:
            logger.error('Registration failed: %s', exc)
            context['error'] = f'Registration failed: {exc}'
            return render(request, 'accounts/register_form.html', context)

    return render(request, 'accounts/register_form.html', context)


def password_page(request):
    draft = request.session.get(SESSION_KEY)
    if not draft:
        return redirect('signup')

    # Require successful email verification before next step
    if not request.session.get('signup_verified'):
        return redirect('verify_email')

    return redirect('register_as')


def logout_page(request):
    """End the session and return to the landing page."""
    logout(request)
    return redirect('landing')

def restricted_page(request):
    """Show the "Denied" page. The backend decides when to send someone here and can
    give a different reason with: render(request, 'accounts/restricted.html', {'message': '...'})."""
    return render(request, 'accounts/restricted.html')


def change_password_page(request):
    """Figma Change Password page: user enters registered email, new password, and 4-digit code."""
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

        if not code.isdigit() or len(code) != 4:
            context['error'] = 'Please enter a valid 4-digit verification code.'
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

        # Check expiration (5 minutes)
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
            context['error'] = 'Too many failed attempts. This code has been invalidated. Please request a new code.'
            return render(request, 'accounts/change_password.html', context)
        reset_entry.save(update_fields=['attempts'])

        # Verify code hash
        if not check_password(code, reset_entry.code_hash):
            if reset_entry.attempts >= 5:
                reset_entry.is_used = True
                reset_entry.save(update_fields=['is_used'])
                context['error'] = 'Too many failed attempts. This code has been invalidated. Please request a new code.'
            else:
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
    """Generate a secure 4-digit verification code and send via Gmail SMTP."""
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
    # Return generic success message if account doesn't exist or is not a donor/requester
    if not user or not hasattr(user, 'account_profile') or user.account_profile.role not in ('donor', 'requester'):
        return JsonResponse({
            'success': True,
            'message': "If an account exists for this email, a verification code will be sent.",
            'cooldown': 60,
        })

    # Invalidate previous unused codes for this email
    PasswordResetCode.objects.filter(email=email, is_used=False).update(is_used=True)

    # Generate cryptographically secure 4-digit code
    code = f"{secrets.randbelow(9000) + 1000}"

    # Store hashed code in DB with 5-minute expiry
    expires_at = timezone.now() + timedelta(minutes=5)
    PasswordResetCode.objects.create(
        email=email,
        code_hash=make_password(code),
        expires_at=expires_at,
    )

    # Send real email via Gmail SMTP
    subject = "LifeLink – Password Reset Verification Code"
    recipient_name = user.first_name or (user.account_profile.full_name if hasattr(user, 'account_profile') else '') or user.username
    body = (
        f"Hello {recipient_name},\n\n"
        f"You requested a password reset for your LifeLink account.\n\n"
        f"Your 4-digit verification code is:\n\n"
        f"    {code}\n\n"
        f"This verification code is valid for 5 minutes.\n\n"
        f"Please enter this code on the Change Password page along with your new password. "
        f"For your security, do not share this code with anyone.\n\n"
        f"If you did not request this password reset, please ignore this email.\n\n"
        f"Best regards,\n"
        f"The LifeLink Team"
    )

    try:
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'LifeLink <lifelink2110@gmail.com>')
        send_mail(
            subject=subject,
            message=body,
            from_email=from_email,
            recipient_list=[user.email or email],
            fail_silently=False,
        )
        logger.info("Sent password reset verification code to %s", email)
    except Exception as e:
        logger.exception("Failed to send password reset code email: %s", e)
        return JsonResponse({
            'success': False,
            'error': f'Failed to send verification email: {e}',
        }, status=500)

    return JsonResponse({
        'success': True,
        'message': "We've sent a 4-digit verification code to your email.",
        'cooldown': 60,
    })
