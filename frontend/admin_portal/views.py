import re
import base64
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from accounts.models import (
    AccountProfile,
    BloodType,
    Barangay,
    DonorProfile,
    DonorApplication,
    HospitalPersonnel,
    BloodRequest,
)
from accounts.notifications import (
    notify_role_application_approved,
    notify_role_application_rejected,
)
from accounts.services import mark_donor_inactive, reactivate_donor_account


def admin_required(view_func):
    """Ensure user is logged in and possesses administrator privileges."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        is_admin = (
            request.user.is_staff
            or request.user.is_superuser
            or (
                hasattr(request.user, 'account_profile')
                and request.user.account_profile.role == AccountProfile.Role.ADMIN
            )
        )
        if not is_admin:
            messages.error(request, 'Access denied. Administrator privileges required.')
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return _wrapped


def admin_login(request):
    """Separate Admin Portal login has been removed. Redirect to unified login."""
    if request.user.is_authenticated:
        is_admin = (
            request.user.is_staff
            or request.user.is_superuser
            or (
                hasattr(request.user, 'account_profile')
                and request.user.account_profile.role == AccountProfile.Role.ADMIN
            )
        )
        if is_admin:
            return redirect('admin_dashboard')
    return redirect('login')


def admin_logout(request):
    """End administrator session and redirect to Admin Login."""
    logout(request)
    return redirect('login')


@admin_required
def admin_dashboard(request):
    """Main Admin Portal Dashboard recreating all 5 Figma visual states."""
    active_tab = request.GET.get('tab', 'applications')
    if active_tab not in ('applications', 'personnel', 'donor_status', 'inactive', 'records'):
        active_tab = 'applications'

    application_filter = request.GET.get('filter', 'pending').strip().lower()
    if application_filter not in ('all', 'pending', 'approved', 'rejected'):
        application_filter = 'pending'

    # Handle POST actions
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'register_personnel':
            hospital_name = request.POST.get('hospital_name', '').strip()
            personnel_name = request.POST.get('personnel_name', '').strip()
            staff_role = request.POST.get('staff_role', '').strip()
            password = request.POST.get('password', '')

            if not (hospital_name and personnel_name and staff_role and password):
                messages.error(request, 'Please fill in all required fields (Hospital, Personnel Name, Staff Role, and Set Password).')
                return redirect('/admin-portal/?tab=personnel')

            if len(password) < 6:
                messages.error(request, 'Password must be at least 6 characters long.')
                return redirect('/admin-portal/?tab=personnel')

            # Prevent duplicate personnel records in the same hospital
            existing_hp = HospitalPersonnel.objects.filter(
                personnel_name__iexact=personnel_name,
                hospital_name__iexact=hospital_name,
            ).first()
            if existing_hp:
                messages.error(request, f'Personnel "{personnel_name}" is already registered at {hospital_name}.')
                return redirect('/admin-portal/?tab=personnel')

            # Generate a clean username for login
            clean_name = re.sub(r'[^a-zA-Z0-9]', '', personnel_name.lower()) or 'personnel'
            candidate_username = f"hp_{clean_name}"
            final_username = candidate_username
            counter = 1
            while User.objects.filter(username=final_username).exists():
                final_username = f"{candidate_username}_{counter}"
                counter += 1

            # Create User account with hashed password
            user = User.objects.create_user(
                username=final_username,
                password=password,
            )

            # Create or update AccountProfile with HOSPITAL_PERSONNEL role
            AccountProfile.objects.create(
                user=user,
                full_name=personnel_name,
                role=AccountProfile.Role.HOSPITAL_PERSONNEL,
                account_status=AccountProfile.Status.ACTIVE,
            )

            # Create HospitalPersonnel linked to user
            hp = HospitalPersonnel.objects.create(
                user=user,
                hospital_name=hospital_name,
                personnel_name=personnel_name,
                staff_role=staff_role,
            )
            messages.success(request, f'Hospital Personnel "{personnel_name}" successfully registered! (Login Username: {final_username})')
            return redirect('/admin-portal/?tab=personnel')

        elif action == 'edit_personnel':
            personnel_id = request.POST.get('personnel_id')
            hp = get_object_or_404(HospitalPersonnel, id=personnel_id)
            hospital_name = request.POST.get('hospital_name', '').strip()
            personnel_name = request.POST.get('personnel_name', '').strip()
            staff_role = request.POST.get('staff_role', '').strip()
            password = request.POST.get('password', '')

            if not (hospital_name and personnel_name and staff_role):
                messages.error(request, 'Hospital, Personnel Name, and Staff Role are required.')
                return redirect('/admin-portal/?tab=personnel')

            # Check duplicate against other personnel
            duplicate = HospitalPersonnel.objects.filter(
                personnel_name__iexact=personnel_name,
                hospital_name__iexact=hospital_name,
            ).exclude(id=hp.id).first()
            if duplicate:
                messages.error(request, f'Another personnel named "{personnel_name}" already exists at {hospital_name}.')
                return redirect('/admin-portal/?tab=personnel')

            hp.hospital_name = hospital_name
            hp.personnel_name = personnel_name
            hp.staff_role = staff_role

            # If password provided, update user password
            if password:
                if len(password) < 6:
                    messages.error(request, 'Password must be at least 6 characters long.')
                    return redirect('/admin-portal/?tab=personnel')
                if hp.user:
                    hp.user.set_password(password)
                    hp.user.save()
                else:
                    clean_name = re.sub(r'[^a-zA-Z0-9]', '', personnel_name.lower()) or 'personnel'
                    candidate_username = f"hp_{clean_name}"
                    final_username = candidate_username
                    counter = 1
                    while User.objects.filter(username=final_username).exists():
                        final_username = f"{candidate_username}_{counter}"
                        counter += 1
                    new_user = User.objects.create_user(username=final_username, password=password)
                    AccountProfile.objects.create(
                        user=new_user,
                        full_name=personnel_name,
                        role=AccountProfile.Role.HOSPITAL_PERSONNEL,
                        account_status=AccountProfile.Status.ACTIVE,
                    )
                    hp.user = new_user

            # Keep AccountProfile full_name in sync
            if hp.user and hasattr(hp.user, 'account_profile'):
                hp.user.account_profile.full_name = personnel_name
                hp.user.account_profile.save(update_fields=['full_name'])

            hp.save()
            messages.success(request, f'Hospital Personnel "{personnel_name}" updated successfully.')
            return redirect('/admin-portal/?tab=personnel')

        elif action == 'approve_application':
            app_id = request.POST.get('application_id')
            application = get_object_or_404(DonorApplication, id=app_id)
            application.status = DonorApplication.ApplicationStatus.APPROVED
            application.save()

            # Update registration_status and set the one-time approval page flag
            if application.user and hasattr(application.user, 'account_profile'):
                profile = application.user.account_profile
                approved_role = application.application_role or AccountProfile.Role.DONOR
                has_active_process = False
                if profile.role != approved_role:
                    active_statuses = [
                        BloodRequest.RequestStatus.PENDING,
                        BloodRequest.RequestStatus.ACCEPTED,
                    ]
                    if profile.role == AccountProfile.Role.REQUESTER:
                        has_active_process = BloodRequest.objects.filter(
                            requester=application.user,
                            status__in=active_statuses,
                        ).exists()
                    elif profile.role == AccountProfile.Role.DONOR:
                        has_active_process = BloodRequest.objects.filter(
                            donor=application.user,
                            status__in=active_statuses,
                        ).exists()

                # Keep the current role active if a blood process started while
                # the additional role application was waiting for review.
                if not has_active_process:
                    profile.role = approved_role
                profile.registration_status = AccountProfile.RegistrationStatus.APPROVED
                profile.show_approval_page = not has_active_process
                profile.registration_rejection_reason = ''
                profile.save(update_fields=[
                    'role',
                    'registration_status',
                    'show_approval_page',
                    'registration_rejection_reason',
                ])

            # Send approval email
            notify_role_application_approved(application)
            messages.success(request, f'Application for "{application.full_name}" has been approved.')
            return redirect('/admin-portal/?tab=applications')

        elif action == 'reject_application':
            app_id = request.POST.get('application_id')
            # Merge dropdown choice + optional details into one rejection_reason string
            reason_choice = request.POST.get('rejection_reason_choice', '').strip()
            reason_details = request.POST.get('rejection_reason_details', '').strip()
            if reason_details:
                rejection_reason = f"{reason_choice}: {reason_details}" if reason_choice else reason_details
            else:
                rejection_reason = reason_choice
            application = get_object_or_404(DonorApplication, id=app_id)
            application.status = DonorApplication.ApplicationStatus.REJECTED
            application.rejection_reason = rejection_reason
            application.save()

            # Update registration_status and persist the rejection reason on the profile
            if application.user and hasattr(application.user, 'account_profile'):
                profile = application.user.account_profile
                # Rejecting an additional role must not disable the user's
                # already-approved active role.
                if profile.role == (application.application_role or AccountProfile.Role.DONOR):
                    profile.registration_status = AccountProfile.RegistrationStatus.REJECTED
                    profile.show_approval_page = False
                    profile.registration_rejection_reason = rejection_reason
                    profile.save(update_fields=[
                        'registration_status',
                        'show_approval_page',
                        'registration_rejection_reason',
                    ])

            # Send rejection email with reason
            notify_role_application_rejected(application, rejection_reason)
            messages.info(request, f'Application for "{application.full_name}" has been rejected.')
            return redirect('/admin-portal/?tab=applications')

        elif action == 'reactivate_account':
            profile_id = request.POST.get('profile_id')
            profile = get_object_or_404(
                AccountProfile,
                id=profile_id,
                role=AccountProfile.Role.DONOR,
            )
            if reactivate_donor_account(profile.user):
                messages.success(request, f'Account for "{profile.full_name}" has been reactivated.')
            else:
                messages.info(request, f'Account for "{profile.full_name}" is already active.')
            donor_filter = request.POST.get('filter') or request.GET.get('filter', 'all')
            return redirect(f'/admin-portal/?tab=donor_status&filter={donor_filter}')

        elif action in ('deactivate_account', 'mark_inactive'):
            profile_id = request.POST.get('profile_id')
            profile = get_object_or_404(
                AccountProfile,
                id=profile_id,
                role=AccountProfile.Role.DONOR,
            )
            reason = request.POST.get('inactive_reason', '').strip()
            reason_other = request.POST.get('inactive_reason_other', '').strip()
            valid_reasons = {value for value, _label in AccountProfile.InactivationReason.choices}
            donor_filter = request.POST.get('filter', 'all').lower()
            if donor_filter not in ('all', 'available', 'offline', 'inactive'):
                donor_filter = 'all'

            if reason not in valid_reasons:
                messages.error(request, 'Select a reason before marking this donor inactive.')
                return redirect(f'/admin-portal/?tab=donor_status&filter={donor_filter}')
            if reason == AccountProfile.InactivationReason.OTHER and not reason_other:
                messages.error(request, 'Enter a custom reason when selecting Other.')
                return redirect(f'/admin-portal/?tab=donor_status&filter={donor_filter}')

            result = mark_donor_inactive(profile.user, reason, reason_other)
            if result['changed']:
                messages.success(
                    request,
                    f'Account for "{profile.full_name}" has been marked Inactive.',
                    extra_tags='inactive-toast',
                )
            else:
                messages.info(request, f'Account for "{profile.full_name}" is already Inactive.')
            if not result['email_sent']:
                messages.warning(request, 'The inactivity email could not be sent yet and will be retried.')
            return redirect('/admin-portal/?tab=donor_status&filter=inactive')

    # Data queries
    if active_tab in ('donor_status', 'inactive'):
        active_tab = 'donor_status'

    donor_filter = request.GET.get('filter', 'all').lower()
    if donor_filter not in ('all', 'available', 'offline', 'inactive'):
        donor_filter = 'all'

    donor_accounts = AccountProfile.objects.filter(
        role=AccountProfile.Role.DONOR,
    ).select_related(
        'user',
        'user__donor_profile',
        'user__donor_profile__blood_type',
    ).order_by('-last_activity', '-user__date_joined')

    donor_cards = []
    filter_counts = {'all': 0, 'available': 0, 'offline': 0, 'inactive': 0}
    now = timezone.now()

    for acc in donor_accounts:
        donor = DonorProfile.objects.select_related('blood_type').filter(user_id=acc.user_id).first()
        is_active = (acc.account_status == AccountProfile.Status.ACTIVE)
        is_online = donor.is_online if donor else False
        is_available = bool(is_active and is_online)

        filter_counts['all'] += 1
        if not is_active:
            filter_counts['inactive'] += 1
        elif is_online:
            filter_counts['available'] += 1
        else:
            filter_counts['offline'] += 1

        last_active_str = 'Never'
        if acc.last_activity:
            diff = now - acc.last_activity
            if diff.days == 0:
                if diff.seconds < 60:
                    last_active_str = 'Just now'
                elif diff.seconds < 3600:
                    last_active_str = f'{diff.seconds // 60}m ago'
                else:
                    last_active_str = f'{diff.seconds // 3600}h ago'
            elif diff.days == 1:
                last_active_str = 'Yesterday'
            elif diff.days < 7:
                last_active_str = f'{diff.days}d ago'
            else:
                last_active_str = timezone.localtime(acc.last_activity).strftime('%b %d, %Y')

        if acc.inactivity_email_sent:
            sent_at = timezone.localtime(acc.inactivity_email_sent_at).strftime('%b %d') if acc.inactivity_email_sent_at else ''
            email_status = f'7-day reminder sent ({sent_at})' if sent_at else '7-day reminder sent'
        else:
            email_status = 'Not sent'

        inactive_reason_display = (
            acc.get_inactive_reason_display() if acc.inactive_reason else ''
        )
        if (
            acc.inactive_reason == AccountProfile.InactivationReason.OTHER
            and acc.inactive_reason_other
        ):
            inactive_reason_display = f'Other: {acc.inactive_reason_other}'

        donor_cards.append({
            'profile_id': acc.id,
            'user_id': acc.user_id,
            'full_name': acc.full_name or acc.user.username,
            'username': acc.user.username,
            'email': acc.user.email or 'No email set',
            'blood_type': donor.blood_type.code if donor and donor.blood_type else 'N/A',
            'avatar': acc.profile_picture_data if acc.profile_picture_data else '',
            'barangay': acc.barangay or 'Quezon City',
            'phone_number': acc.phone_number or 'N/A',
            'is_active': is_active,
            'account_status': acc.account_status,
            'is_online': is_online,
            'is_available': is_available,
            'availability_display': 'Online' if is_online else 'Offline',
            'last_active_display': last_active_str,
            'last_activity': acc.last_activity,
            'email_status': email_status,
            'inactive_reason_display': inactive_reason_display,
        })

    if donor_filter == 'available':
        filtered_donors = [d for d in donor_cards if d['is_available']]
    elif donor_filter == 'offline':
        filtered_donors = [d for d in donor_cards if d['is_active'] and not d['is_online']]
    elif donor_filter == 'inactive':
        filtered_donors = [d for d in donor_cards if not d['is_active']]
    else:
        filtered_donors = donor_cards

    all_applications = DonorApplication.objects.select_related('user', 'blood_type').all()
    pending_applications = all_applications.filter(status=DonorApplication.ApplicationStatus.PENDING)
    approved_applications = all_applications.filter(status=DonorApplication.ApplicationStatus.APPROVED)
    rejected_applications = all_applications.filter(status=DonorApplication.ApplicationStatus.REJECTED)
    visible_applications = (
        all_applications
        if application_filter == 'all'
        else all_applications.filter(status=application_filter)
    )

    inactive_accounts = AccountProfile.objects.filter(
        role=AccountProfile.Role.DONOR,
        account_status=AccountProfile.Status.INACTIVE
    ).select_related('user')

    personnel_records = HospitalPersonnel.objects.all()

    admin_records = BloodRequest.objects.all().select_related(
        'requester', 'donor', 'blood_type',
        'requester__account_profile', 'donor__account_profile'
    )

    context = {
        'active_tab': active_tab,
        'application_filter': application_filter,
        'donor_filter': donor_filter,
        'filter_counts': filter_counts,
        'filtered_donors': filtered_donors,
        'pending_applications': pending_applications,
        'approved_applications': approved_applications,
        'rejected_applications': rejected_applications,
        'all_applications': all_applications,
        'visible_applications': visible_applications,
        'inactive_accounts': inactive_accounts,
        'personnel_records': personnel_records,
        'admin_records': admin_records,
        'user': request.user,
    }
    return render(request, 'admin_portal/dashboard.html', context)


@admin_required
def application_details_json(request, app_id):
    """Return JSON details of an application matching exact Figma modal layout."""
    app = get_object_or_404(DonorApplication, id=app_id)
    bt_code = app.blood_type.code if app.blood_type else 'O'
    bt_clean = bt_code.replace('+', '').replace('-', '') or 'O'

    return JsonResponse({
        'id': app.id,
        'full_name': app.full_name,
        'formatted_name': app.formatted_name or (
            f"{app.full_name.split()[-1]}, {' '.join(app.full_name.split()[:-1])}" if ' ' in app.full_name else app.full_name
        ),
        'application_role': app.application_role or 'donor',
        'sex': app.sex or 'Male',
        'barangay': app.barangay or 'Culiat',
        'city': app.city or 'Quezon City',
        'date_born': app.date_born or 'April 14, 2000',
        'last_donated': app.last_donated or 'January 17, 2026',
        'phone_number': app.phone_number or '0945 757 2854',
        'blood_type': bt_clean,
        'blood_type_full': bt_code,
        'status': app.status,
        'notes': app.notes or 'No additional notes provided.',
        'rejection_reason': app.rejection_reason or '',
        'created_at': timezone.localtime(app.created_at).strftime('%B %d, %Y'),
    })


@admin_required
def record_details_json(request, record_id):
    """Return JSON details of an admin blood request record."""
    rec = get_object_or_404(
        BloodRequest.objects.select_related(
            'requester', 'donor', 'blood_type',
            'requester__account_profile', 'donor__account_profile'
        ),
        id=record_id,
    )
    donor_name = getattr(rec.donor.account_profile, 'full_name', rec.donor.username) if hasattr(rec.donor, 'account_profile') else rec.donor.username
    requester_name = getattr(rec.requester.account_profile, 'full_name', rec.requester.username) if hasattr(rec.requester, 'account_profile') else rec.requester.username

    return JsonResponse({
        'id': rec.id,
        'donor_name': donor_name,
        'requester_name': requester_name,
        'hospital_name': rec.hospital_name,
        'hospital_address': rec.hospital_address or 'Quezon City',
        'blood_type': rec.blood_type.code,
        'urgency': rec.urgency,
        'status': rec.status,
        'donation_time': timezone.localtime(rec.donation_time).strftime('%B %d, %Y %I:%M %p'),
        'deadline': rec.deadline.strftime('%B %d, %Y'),
        'note': rec.note or 'No notes recorded.',
    })


@admin_required
def donor_details_json(request, user_id):
    """Return JSON details of a donor for the View modal."""
    account = get_object_or_404(
        AccountProfile.objects.select_related(
            'user',
            'user__donor_profile',
            'user__donor_profile__blood_type',
        ),
        user_id=user_id,
        role=AccountProfile.Role.DONOR,
    )
    user = account.user
    donor = getattr(user, 'donor_profile', None)

    return JsonResponse({
        'id': user.id,
        'full_name': account.full_name if account else user.username,
        'username': user.username,
        'email': user.email or 'N/A',
        'phone_number': account.phone_number if account else 'N/A',
        'barangay': account.barangay if account else 'Quezon City',
        'blood_type': donor.blood_type.code if donor and donor.blood_type else 'N/A',
        'last_donation': (
            donor.last_donation_date.strftime('%B %d, %Y')
            if donor and donor.last_donation_date else 'No Record Yet'
        ),
        'availability': 'Online (Available)' if donor and donor.is_online else 'Offline',
        'is_online': bool(donor and donor.is_online),
        'account_status': account.get_account_status_display(),
        'is_active': account.account_status == AccountProfile.Status.ACTIVE,
        'last_active': timezone.localtime(account.last_activity).strftime('%B %d, %Y at %I:%M %p') if account.last_activity else 'Never',
        'inactivity_warning_sent': account.inactivity_email_sent,
        'inactivity_warning_at': timezone.localtime(account.inactivity_email_sent_at).strftime('%B %d, %Y at %I:%M %p') if account.inactivity_email_sent_at else 'None',
        'avatar': account.profile_picture_data if account.profile_picture_data else '',
    })

