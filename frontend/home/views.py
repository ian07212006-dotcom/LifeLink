from django.shortcuts import redirect, render
from accounts.models import AccountProfile, BloodRequest, DonorProfile, RequesterProfile


def home_page(request):
    """Home page intended ONLY for donors and requesters.

    Unauthenticated visitors are redirected to login.
    Administrators are redirected to the dedicated Admin Dashboard.
    Hospital personnel are redirected to the Hospital Dashboard.
    Pending users are redirected to the Pending Verification page.
    Regular users choose between Donate Blood and Request Blood here.
    """
    if not request.user.is_authenticated:
        return redirect('login')

    is_admin = bool(
        request.user.is_staff
        or request.user.is_superuser
        or (
            hasattr(request.user, 'account_profile')
            and request.user.account_profile.role == 'admin'
        )
    )
    if is_admin:
        return redirect('admin_dashboard')

    account = getattr(request.user, 'account_profile', None)
    if account is not None and account.role == 'hospital_personnel':
        return redirect('hospital_dashboard')

    # Enforce registration-status gates for donor/requester roles
    if account is not None and account.role in ('donor', 'requester'):
        reg = account.registration_status
        if reg == AccountProfile.RegistrationStatus.PENDING:
            return redirect('pending_verification')
        if reg == AccountProfile.RegistrationStatus.REJECTED:
            return redirect('registration_rejected')
        if reg == AccountProfile.RegistrationStatus.APPROVED and account.show_approval_page:
            return redirect('registration_approved')

    role = account.role if account else ''
    active_statuses = [BloodRequest.RequestStatus.PENDING, BloodRequest.RequestStatus.ACCEPTED]
    active_as_requester = BloodRequest.objects.filter(
        requester=request.user, status__in=active_statuses,
    ).exists()
    active_as_donor = BloodRequest.objects.filter(
        donor=request.user, status__in=active_statuses,
    ).exists()
    can_request = role == AccountProfile.Role.REQUESTER or not active_as_donor
    can_donate = role == AccountProfile.Role.DONOR or not active_as_requester

    return render(request, "home/home.html", {
        'can_request': can_request,
        'can_donate': can_donate,
        'requester_registered': RequesterProfile.objects.filter(user=request.user).exists(),
        'donor_registered': DonorProfile.objects.filter(user=request.user).exists(),
        'request_lock_message': 'Finish or cancel your active donor request before switching to Requester.',
        'donate_lock_message': 'Finish or cancel your active blood request before switching to Donor.',
    })
