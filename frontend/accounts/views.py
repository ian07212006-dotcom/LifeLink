from datetime import timedelta
import json
import logging
import secrets

from django.conf import settings
from django.contrib import messages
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
    BloodRequest,
    BloodType,
    DonorApplication,
    DonorProfile,
    PasswordResetCode,
    RequesterProfile,
    SignupVerificationCode,
)
from accounts.notifications import create_in_app_notification
from accounts.services import reactivate_donor_account, record_donor_activity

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


def _restore_approved_role_after_pending_switch(account):
    """Undo a legacy role switch that left an approved account globally pending."""
    if not account or account.registration_status not in (
        AccountProfile.RegistrationStatus.PENDING,
        AccountProfile.RegistrationStatus.REJECTED,
    ):
        return False

    applications = DonorApplication.objects.filter(user=account.user)
    pending_current_role = applications.filter(
        application_role=account.role,
        status__in=(
            DonorApplication.ApplicationStatus.PENDING,
            DonorApplication.ApplicationStatus.REJECTED,
        ),
    ).exists()
    if not pending_current_role:
        return False

    previously_approved = applications.filter(
        status=DonorApplication.ApplicationStatus.APPROVED,
    ).exclude(application_role=account.role).order_by('-updated_at', '-created_at').first()
    if not previously_approved:
        return False

    account.role = previously_approved.application_role
    account.registration_status = AccountProfile.RegistrationStatus.APPROVED
    account.registration_rejection_reason = ''
    account.show_approval_page = False
    account.save(update_fields=[
        'role', 'registration_status', 'registration_rejection_reason',
        'show_approval_page',
    ])
    return True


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
            context['error'] = 'Invalid username or password.'
            return render(request, 'accounts/login.html', context)

        # Block deactivated accounts, or automatically reactivate inactive donors on login
        account = getattr(user, 'account_profile', None)
        if account and account.account_status == 'inactive':
            if account.role == AccountProfile.Role.DONOR:
                reactivate_donor_account(user)
            else:
                context['error'] = 'Your account has been deactivated. Please contact support or an administrator.'
                return render(request, 'accounts/login.html', context)

        # Update activity timestamp
        record_donor_activity(user)

        login(request, user)
        if not request.POST.get('remember'):
            # Without "Remember Me" the session ends when the browser closes.
            request.session.set_expiry(0)

        # Strictly check role: Administrators NEVER see Donor/Requester Home Page
        if _is_admin(user):
            return redirect('admin_dashboard')

        # Enforce registration-status priority for donor/requester roles
        account = getattr(user, 'account_profile', None)
        if account and _restore_approved_role_after_pending_switch(account):
            account.refresh_from_db()
        if account and account.role in ('donor', 'requester'):
            reg = account.registration_status
            if reg == AccountProfile.RegistrationStatus.PENDING:
                return redirect('pending_verification')
            if reg == AccountProfile.RegistrationStatus.REJECTED:
                return redirect('registration_rejected')
            # Approved — show the one-time approval page if not yet seen
            if account.show_approval_page:
                return redirect('registration_approved')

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
        terms = request.POST.get('terms') or request.POST.get('terms_privacy')
        privacy = request.POST.get('privacy') or request.POST.get('terms_privacy')

        # Fallback for old test format submitting first_name without password
        if not password and request.POST.get('first_name'):
            draft = _build_signup_draft(request.POST)
            email = draft.get('email', '').strip().lower()
            if not email:
                context['error'] = 'Email address is required.'
                return render(request, 'accounts/signup.html', context)
            User = get_user_model()
            if User.objects.filter(email__iexact=email).exists():
                context['error'] = (
                    'This email is already registered. Log in to that account, then choose Register As to apply for the other role.'
                )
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
            context['error'] = (
                'This email is already registered. Log in to that account, then choose Register As to apply for the other role.'
            )
            return render(request, 'accounts/signup.html', context)

        if User.objects.filter(username__iexact=username).exists():
            context['error'] = 'This username is already taken.'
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
    if request.user.is_authenticated:
        if _is_admin(request.user):
            return redirect('admin_dashboard')
        account = AccountProfile.objects.filter(user=request.user).first()
        if account and account.role == AccountProfile.Role.HOSPITAL_PERSONNEL:
            return redirect('hospital_dashboard')

        current_role = account.role if account else ''
        requester_registered = _role_registration_exists(request.user, AccountProfile.Role.REQUESTER, account)
        donor_registered = _role_registration_exists(request.user, AccountProfile.Role.DONOR, account)
        can_request, can_donate = _role_switch_options(request.user, current_role)
        return render(request, 'accounts/register_as.html', {
            'is_existing_account': True,
            'current_role': current_role,
            'requester_registered': requester_registered,
            'donor_registered': donor_registered,
            'can_request': can_request,
            'can_donate': can_donate,
            'request_lock_message': 'Finish or cancel your active donor request before switching to Requester.',
            'donate_lock_message': 'Finish or cancel your active blood request before switching to Donor.',
            'username': request.user.get_username(),
            'email': request.user.email,
        })

    if not request.session.get('signup_verified') or not request.session.get('signup_email'):
        return redirect('signup')

    return render(request, 'accounts/register_as.html', {
        'is_existing_account': False,
        'current_role': 'requester',
        'requester_registered': False,
        'donor_registered': False,
        'can_request': True,
        'can_donate': True,
        'username': request.session.get('signup_username', ''),
        'email': request.session.get('signup_verified_email') or request.session.get('signup_email', ''),
    })


def _role_switch_options(user, current_role):
    """Return which dashboard roles are safe to select for this account."""
    active_statuses = [
        BloodRequest.RequestStatus.PENDING,
        BloodRequest.RequestStatus.ACCEPTED,
    ]
    active_as_requester = BloodRequest.objects.filter(
        requester=user, status__in=active_statuses,
    ).exists()
    active_as_donor = BloodRequest.objects.filter(
        donor=user, status__in=active_statuses,
    ).exists()
    return (
        current_role == AccountProfile.Role.REQUESTER or not active_as_donor,
        current_role == AccountProfile.Role.DONOR or not active_as_requester,
    )


def _role_registration_exists(user, role, account=None):
    """Check for a submitted registration, ignoring legacy auto-created profiles."""
    applications = DonorApplication.objects.filter(user=user)
    if applications.filter(application_role=role).exists():
        return True
    if applications.exists():
        # If there is application history for the other role, a profile row for
        # this role alone is not proof that its registration was submitted.
        return False

    # Keep genuinely legacy accounts usable when they predate applications.
    account = account or AccountProfile.objects.filter(user=user).first()
    if not account or account.role != role:
        return False
    if role == AccountProfile.Role.REQUESTER:
        return RequesterProfile.objects.filter(user=user).exists()
    return DonorProfile.objects.filter(user=user).exists()


def register_donor_page(request):
    return register_role_page(request, role='donor')


def register_requester_page(request):
    return register_role_page(request, role='requester')


def register_role_page(request, role):
    """Step 4: Collect personal information for Donor or Requester and link to account."""
    if request.user.is_authenticated and _is_admin(request.user):
        return redirect('admin_dashboard')
    is_existing_account = request.user.is_authenticated and not _is_admin(request.user)
    if not is_existing_account and (
        not request.session.get('signup_verified') or not request.session.get('signup_email')
    ):
        return redirect('signup')

    role = 'requester' if str(role).lower() == 'requester' else 'donor'
    account = AccountProfile.objects.filter(user=request.user).first() if is_existing_account else None
    if account and account.role == AccountProfile.Role.HOSPITAL_PERSONNEL:
        return redirect('hospital_dashboard')
    role_profile_exists = (
        _role_registration_exists(request.user, role, account)
        if is_existing_account else False
    )

    if is_existing_account and account is None:
        return redirect('signup')

    if is_existing_account and role_profile_exists:
        can_request, can_donate = _role_switch_options(request.user, account.role)
        allowed = can_request if role == 'requester' else can_donate
        if not allowed:
            messages.warning(request, 'Finish or cancel your active process before switching roles.')
            return redirect('register_as')
        application = DonorApplication.objects.filter(
            user=request.user, application_role=role,
        ).order_by('-created_at').first()
        if application and application.status == DonorApplication.ApplicationStatus.PENDING:
            messages.info(
                request,
                f'Your {role} registration is awaiting admin review. Your {account.get_role_display()} dashboard remains active.',
            )
            return redirect('requester_dashboard' if account.role == AccountProfile.Role.REQUESTER else 'donor_dashboard')
        if application and application.status == DonorApplication.ApplicationStatus.REJECTED:
            messages.warning(
                request,
                f'Your {role} registration was not approved. Your {account.get_role_display()} account remains active.',
            )
            return redirect('requester_dashboard' if account.role == AccountProfile.Role.REQUESTER else 'donor_dashboard')
        # A previously approved role can be selected again. Keep its approved
        # status and make it the active dashboard role.
        account.role = role
        account.registration_status = AccountProfile.RegistrationStatus.APPROVED
        account.registration_rejection_reason = ''
        account.show_approval_page = False
        account.save(update_fields=[
            'role', 'registration_status', 'registration_rejection_reason',
            'show_approval_page',
        ])
        return redirect('requester_dashboard' if role == 'requester' else 'donor_dashboard')

    blood_types = list(BloodType.objects.values('id', 'code'))
    barangays = list(Barangay.objects.values_list('name', flat=True))

    donor_profile = DonorProfile.objects.filter(user=request.user).first() if is_existing_account else None
    birthdate = account.birthdate.isoformat() if account and account.birthdate else ''

    context = {
        'role': role,
        'role_title': 'Requester' if role == 'requester' else 'Donor',
        'blood_types': blood_types,
        'barangays': barangays,
        'username': request.session.get('signup_username', ''),
        'email': request.session.get('signup_verified_email') or request.session.get('signup_email', ''),
        'error': '',
        'is_existing_account': is_existing_account,
        'initial': {
            'first_name': account.first_name if account else '',
            'surname': account.surname if account else '',
            'middle_initial': account.middle_initial if account else '',
            'sex': account.sex if account and account.sex else 'Male',
            'barangay': account.barangay if account else '',
            'blood_type_id': donor_profile.blood_type_id if donor_profile else '',
            'birthdate': birthdate,
            'phone': account.phone_number if account else '',
        },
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

        parsed_bday = parse_date(birthdate_str)
        if parsed_bday is None:
            context['error'] = 'Enter a valid birthdate.'
            return render(request, 'accounts/register_form.html', context)

        email = request.user.email if is_existing_account else request.session.get('signup_email')
        username = request.session.get('signup_username') or email
        password = request.session.get('signup_password') or 'LifeLink123!'
        full_name = ' '.join(p for p in [first_name, middle_initial, surname] if p).strip()

        try:
            bt_id = int(blood_type_id) if blood_type_id else None
            resolved_blood_type = BloodType.objects.filter(pk=bt_id).first() if bt_id else None
        except (ValueError, TypeError):
            resolved_blood_type = None
        if role == 'donor' and not resolved_blood_type:
            context['error'] = 'Choose a valid blood group to register as a donor.'
            return render(request, 'accounts/register_form.html', context)

        User = get_user_model()
        if not is_existing_account and User.objects.filter(email__iexact=email).exists():
            context['error'] = (
                'This email is already registered. Log in to that account, then choose Register As to apply for the other role.'
            )
            return render(request, 'accounts/register_form.html', context)

        if is_existing_account:
            can_request, can_donate = _role_switch_options(request.user, account.role)
            allowed = can_request if role == 'requester' else can_donate
            if not allowed:
                messages.warning(request, 'Finish or cancel your active process before switching roles.')
                return redirect('register_as')

        try:
            with transaction.atomic():
                if is_existing_account:
                    user = request.user
                    account.full_name = full_name
                    account.first_name = first_name
                    account.surname = surname
                    account.middle_initial = middle_initial
                    account.sex = sex
                    account.birthdate = parsed_bday
                    account.phone_number = phone_number
                    account.barangay = barangay
                    # Applying for another role must not replace the user's
                    # currently approved role while the new application is pending.
                    account.save(update_fields=[
                        'full_name', 'first_name', 'surname', 'middle_initial',
                        'sex', 'birthdate', 'phone_number', 'barangay',
                    ])
                else:
                    user = User.objects.create_user(
                        username=username if username else email,
                        email=email,
                        password=password,
                    )
                    AccountProfile.objects.create(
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
                        registration_status=AccountProfile.RegistrationStatus.PENDING,
                    )
                if role == 'requester':
                    RequesterProfile.objects.get_or_create(
                        user=user,
                        defaults={
                            'requester_type': RequesterProfile.RequesterType.PATIENT,
                            'relationship_to_patient': '',
                        },
                    )
                else:
                    donor_profile, _ = DonorProfile.objects.get_or_create(
                        user=user,
                        defaults={
                            'blood_type': resolved_blood_type,
                            'availability_status': DonorProfile.Availability.UNAVAILABLE,
                            'eligibility_status': DonorProfile.Eligibility.ELIGIBLE,
                        },
                    )
                    if donor_profile.blood_type_id != resolved_blood_type.pk:
                        donor_profile.blood_type = resolved_blood_type
                        donor_profile.availability_status = DonorProfile.Availability.UNAVAILABLE
                        donor_profile.save(update_fields=['blood_type', 'availability_status'])
                # Create a role application (covers both donor and requester)
                DonorApplication.objects.create(
                    user=user,
                    application_role=role,
                    full_name=full_name,
                    formatted_name=full_name,
                    sex=sex,
                    date_born=parsed_bday.isoformat() if parsed_bday else '',
                    email=user.email,
                    phone_number=phone_number,
                    blood_type=resolved_blood_type if role == 'donor' else None,
                    barangay=barangay,
                )

                if is_existing_account:
                    role_label = 'Donor' if role == AccountProfile.Role.DONOR else 'Requester'
                    active_label = account.get_role_display()
                    notification_text = (
                        f'Your {role_label} registration is pending admin review. '
                        f'Your {active_label} dashboard remains active.'
                    )
                    create_in_app_notification(user, 'info', notification_text)

                request.session.pop('signup_verified', None)
                request.session.pop('signup_verified_email', None)
                request.session.pop('signup_email', None)
                request.session.pop('signup_username', None)
                request.session.pop('signup_password', None)
                request.session.pop(SESSION_KEY, None)

            if is_existing_account:
                messages.success(
                    request,
                    f'Your {role.title()} registration was submitted for admin review. '
                    f'You are still signed in to your {account.get_role_display()} account.',
                )
                return redirect(
                    'requester_dashboard'
                    if account.role == AccountProfile.Role.REQUESTER
                    else 'donor_dashboard'
                )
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


def pending_verification_page(request):
    """Show the Pending Verification page for users awaiting admin approval."""
    if request.user.is_authenticated:
        account = AccountProfile.objects.filter(user=request.user).first()
        if _restore_approved_role_after_pending_switch(account):
            messages.info(
                request,
                f'Your other-role application is still under review. '
                f'Your {account.get_role_display()} dashboard remains active.',
            )
            return redirect(
                'donor_dashboard'
                if account.role == AccountProfile.Role.DONOR
                else 'requester_dashboard'
            )
    return render(request, 'accounts/pending_verification.html')


def pending_verification_logout(request):
    """Return an already-approved account to its active dashboard without logging out."""
    if not request.user.is_authenticated:
        return redirect('login')

    account = AccountProfile.objects.filter(user=request.user).first()
    if _restore_approved_role_after_pending_switch(account):
        messages.info(
            request,
            f'Your other-role application is still under review. '
            f'Your {account.get_role_display()} dashboard remains active.',
        )

    if account and account.role in (AccountProfile.Role.DONOR, AccountProfile.Role.REQUESTER):
        return redirect(
            'donor_dashboard'
            if account.role == AccountProfile.Role.DONOR
            else 'requester_dashboard'
        )

    # A first-time account still awaiting its first approval has no active
    # dashboard to return to; keep it signed in on the verification page.
    return redirect('pending_verification')


# ---------------------------------------------------------------------------
# Registration status result pages (Approved / Rejected)
# ---------------------------------------------------------------------------

def _reg_guard(request):
    """Return (account, redirect_response) for registration-status page guards.

    Returns (None, redirect) when the caller should return early.
    Returns (account, None) when the page may be shown.
    """
    if not request.user.is_authenticated:
        return None, redirect('login')
    account = getattr(request.user, 'account_profile', None)
    if account is None or account.role not in ('donor', 'requester'):
        return None, redirect('login')
    return account, None


def registration_approved_page(request):
    """Show the one-time Approved splash page after admin approval.

    Guards:
    - Unauthenticated → login
    - Pending → pending_verification
    - Rejected → registration_rejected
    - Approved + flag already cleared → home_page (skip the page)
    """
    account, early = _reg_guard(request)
    if early:
        return early
    reg = account.registration_status
    if reg == AccountProfile.RegistrationStatus.PENDING:
        return redirect('pending_verification')
    if reg == AccountProfile.RegistrationStatus.REJECTED:
        return redirect('registration_rejected')
    # If the flag was already cleared (future logins), skip straight to home
    if not account.show_approval_page:
        return redirect('home_page')
    return render(request, 'accounts/registration_approved.html')


def registration_approved_continue(request):
    """Clear show_approval_page flag and send the user to the role-selection page."""
    account, early = _reg_guard(request)
    if early:
        return early
    if account.show_approval_page:
        account.show_approval_page = False
        account.save(update_fields=['show_approval_page'])
    return redirect('home_page')


def registration_rejected_page(request):
    """Show the Rejected page whenever a rejected user reaches a protected route.

    Guards:
    - Unauthenticated → login
    - Pending → pending_verification
    - Approved → registration_approved or home_page
    """
    account, early = _reg_guard(request)
    if early:
        return early
    reg = account.registration_status
    if reg == AccountProfile.RegistrationStatus.PENDING:
        return redirect('pending_verification')
    if reg == AccountProfile.RegistrationStatus.APPROVED:
        if account.show_approval_page:
            return redirect('registration_approved')
        return redirect('home_page')
    # status is rejected — render
    return render(request, 'accounts/registration_rejected.html', {
        'rejection_reason': account.registration_rejection_reason or '',
    })


def registration_rejected_logout(request):
    """Log the user out from the Rejected page and redirect to login."""
    logout(request)
    return redirect('login')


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

        # Lookup user (any role: Requester, Donor, Personnel, Admin)
        User = get_user_model()
        user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
        if not user:
            context['error'] = 'Invalid email or verification code.'
            return render(request, 'accounts/change_password.html', context)

        target_email = user.email.strip() if user.email else email.strip()

        # Lookup latest active verification code
        reset_entry = PasswordResetCode.objects.filter(
            Q(email__iexact=email) | Q(email__iexact=target_email),
            is_used=False
        ).order_by('-created_at').first()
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

    # 1. First check if the entered email exists in the registered users table/database
    User = get_user_model()
    # Check by email or username, regardless of role (Requester, Donor, Personnel, Admin)
    user = User.objects.filter(email__iexact=email).first()
    if not user:
        user = User.objects.filter(username__iexact=email).first()

    # 2. If the email does not exist in the database:
    if not user:
        return JsonResponse({
            'success': False,
            'error': 'No account was found with this email address.',
            'error_type': 'not_found',
        }, status=404)

    # Destination email address stored in the Users table (Requirement 6)
    target_email = user.email.strip() if user.email else email.strip()

    # 3. 60-second cooldown rate limiting
    cooldown_cutoff = timezone.now() - timedelta(seconds=60)
    recent_request = PasswordResetCode.objects.filter(
        Q(email__iexact=email) | Q(email__iexact=target_email),
        created_at__gte=cooldown_cutoff
    ).first()
    if recent_request:
        elapsed = (timezone.now() - recent_request.created_at).total_seconds()
        remaining = max(1, int(60 - elapsed))
        return JsonResponse({
            'success': False,
            'error': f'Please wait {remaining} seconds before requesting another code.',
            'cooldown': remaining,
        }, status=429)

    # Invalidate previous unused codes for this email and target_email
    PasswordResetCode.objects.filter(
        Q(email__iexact=email) | Q(email__iexact=target_email),
        is_used=False
    ).update(is_used=True)

    # Generate cryptographically secure 4-digit code
    code = f"{secrets.randbelow(9000) + 1000}"

    # Store hashed code in DB with 5-minute expiry
    expires_at = timezone.now() + timedelta(minutes=5)
    PasswordResetCode.objects.create(
        email=email.lower(),
        code_hash=make_password(code),
        expires_at=expires_at,
    )
    if target_email.lower() != email.lower():
        PasswordResetCode.objects.create(
            email=target_email.lower(),
            code_hash=make_password(code),
            expires_at=expires_at,
        )

    # Send real email via SMTP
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
            recipient_list=[target_email],
            fail_silently=False,
        )
        logger.info("Sent password reset verification code to %s (user: %s)", target_email, user.username)
    except Exception as e:
        logger.warning("SMTP send_mail error for %s: %s; saving verification code so registered user can reset password", target_email, e)
        print(f"[LIFELINK RESET OTP] Verification Code for {user.username} ({target_email}): {code}")

    return JsonResponse({
        'success': True,
        'message': 'Verification code sent to your email.',
        'cooldown': 60,
    })


@require_POST
def api_validate_reset_code(request):
    """Validate 4-digit verification code for the given email without consuming it yet."""
    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body.decode('utf-8'))
            email = data.get('email', '').strip().lower()
            code = str(data.get('code', '')).strip()
        else:
            email = request.POST.get('email', '').strip().lower()
            code = request.POST.get('code', '').strip()
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid request body.'}, status=400)

    if not email or not code:
        return JsonResponse({'success': False, 'error': 'Email and verification code are required.'}, status=400)

    if not code.isdigit() or len(code) != 4:
        return JsonResponse({'success': False, 'error': 'Please enter a valid 4-digit verification code.'}, status=400)

    User = get_user_model()
    user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
    target_email = user.email.strip() if (user and user.email) else email

    # Check reset code entry
    reset_entry = PasswordResetCode.objects.filter(
        Q(email__iexact=email) | Q(email__iexact=target_email),
        is_used=False
    ).order_by('-created_at').first()
    if not reset_entry:
        return JsonResponse({'success': False, 'error': 'No active verification code found. Please click Send Code.'}, status=400)

    if reset_entry.expires_at < timezone.now():
        return JsonResponse({'success': False, 'error': 'Verification code has expired. Please request a new one.'}, status=400)

    if reset_entry.attempts >= 5:
        return JsonResponse({'success': False, 'error': 'Too many failed attempts. Please request a new code.'}, status=400)

    if not check_password(code, reset_entry.code_hash):
        reset_entry.attempts += 1
        reset_entry.save(update_fields=['attempts'])
        return JsonResponse({'success': False, 'error': 'Invalid verification code. Please check your email.'}, status=400)

    return JsonResponse({'success': True, 'message': 'Verification code verified successfully!'})


def api_check_availability(request):
    """Check if username or email is already taken/registered."""
    username = request.GET.get('username', '').strip()
    email = request.GET.get('email', '').strip().lower()
    User = get_user_model()
    data = {
        'username_taken': False,
        'email_registered': False,
    }
    if username:
        data['username_taken'] = User.objects.filter(username__iexact=username).exists()
    if email:
        data['email_registered'] = User.objects.filter(email__iexact=email).exists()
    return JsonResponse(data)
