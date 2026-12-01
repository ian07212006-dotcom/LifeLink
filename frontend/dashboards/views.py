import json
from datetime import datetime

from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash, get_user_model
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from accounts.models import (
    AccountProfile,
    AppNotification,
    BloodRequest,
    BloodType,
    DonorApplication,
    DonorProfile,
    RequesterProfile,
)
from accounts.notifications import (
    create_in_app_notification,
    email_donor_on_reschedule_accepted,
    email_donor_on_reschedule_rejected,
    email_requester_on_acceptance,
    email_requester_on_reschedule,
)
from accounts.services import has_approved_role, record_donor_activity


def _expire_stale_requests():
    """Requests past their deadline are marked expired so both views agree."""
    BloodRequest.objects.filter(
        status=BloodRequest.RequestStatus.PENDING,
        deadline__lt=timezone.localdate(),
    ).update(status=BloodRequest.RequestStatus.EXPIRED)


def _time_ago(moment):
    diff = timezone.now() - moment
    if diff.days > 0:
        return f'{diff.days} day{"s" if diff.days > 1 else ""} ago'
    if diff.seconds > 3600:
        hours = diff.seconds // 3600
        return f'{hours} hour{"s" if hours > 1 else ""} ago'
    return f'{max(1, diff.seconds // 60)} minutes ago'


def _profile(request, active_role=None):
    """Sidebar details for the signed-in user instead of the sample values."""
    # Always fetch a fresh copy from DB to avoid stale OneToOne cache after profile edits.
    account = AccountProfile.objects.filter(user=request.user).first()
    # Build avatar_url — empty string means no picture (browser shows no img)
    _avatar = ''
    if account and account.profile_picture_data:
        _avatar = account.profile_picture_data

    donor = DonorProfile.objects.filter(user=request.user).first()
    profile = {
        'name': account.full_name if account else request.user.get_username(),
        'role': active_role or (account.get_role_display() if account else 'Account'),
        'barangay': account.barangay if account else '',
        'phone_number': account.phone_number if account else '',
        'email': request.user.email or request.user.get_username(),
        'push_notification_enabled': account.push_notification_enabled if account else True,
        'avatar_url': _avatar,
        'blood_type': donor.blood_type.code if donor and donor.blood_type else '',
        'last_donation': (
            donor.last_donation_date.strftime('%B %d, %Y')
            if donor and donor.last_donation_date else 'None yet'
        ),
    }
    if donor is not None:
        profile['is_donor'] = True
        profile['available'] = donor.is_online
        profile['availability_label'] = (
            'AVAILABLE' if donor.is_online else 'UNAVAILABLE'
        )
        profile['eligibility'] = donor.get_eligibility_status_display()
    return profile


def _get_profile_context(request):
    """Detailed profile data for the Settings and Profile page."""
    account = AccountProfile.objects.filter(user=request.user).first()
    donor = DonorProfile.objects.filter(user=request.user).first()
    
    first_name = account.first_name if account else ''
    surname = account.surname if account else ''
    mi = account.middle_initial if account else ''
    
    # If first_name or surname not yet stored, parse from full_name
    if account and account.full_name and (not first_name or not surname):
        parts = account.full_name.strip().split()
        if len(parts) == 1:
            first_name = parts[0]
        elif len(parts) == 2:
            first_name = parts[0]
            surname = parts[1]
        elif len(parts) >= 3:
            first_name = parts[0]
            mi = parts[1]
            surname = ' '.join(parts[2:])

    avatar_url = ''
    if account and account.profile_picture_data:
        avatar_url = account.profile_picture_data

    last_donation = 'No Data Yet'
    blood_type = ''
    if donor:
        blood_type = donor.blood_type.code if donor.blood_type else ''
        if donor.last_donation_date:
            last_donation = donor.last_donation_date.strftime('%B %d, %Y')

    is_donor = bool(account and account.role == AccountProfile.Role.DONOR)

    # Format birthdate consistently as YYYY-MM-DD for standard HTML date input
    birthdate_val = ''
    if account and account.birthdate:
        if hasattr(account.birthdate, 'strftime'):
            birthdate_val = account.birthdate.strftime('%Y-%m-%d')
        else:
            birthdate_val = str(account.birthdate)

    return {
        'name': account.full_name if account else request.user.get_username(),
        'username': request.user.username,
        'first_name': first_name,
        'surname': surname,
        'middle_initial': mi,
        'role': 'Donor' if is_donor else 'Requester',
        'blood_type': blood_type,
        'sex': account.sex if account and account.sex else 'Male',
        'barangay': account.barangay if account else '',
        'phone_number': account.phone_number if account else '',
        'birthdate': birthdate_val,
        'email': request.user.email or request.user.username,
        'push_notification_enabled': account.push_notification_enabled if account else True,
        'profile_picture_data': account.profile_picture_data if account else '',
        'avatar_url': avatar_url,
        'last_donation': last_donation,
        'available': donor.is_online if donor else False,
    }


def _channel(blood_request, index, default='N/A'):
    channels = blood_request.communication_channels or []
    if index < len(channels):
        return channels[index]
    return default


def _local_datetime_text(value, date_format):
    """Format a stored datetime in the project's local timezone."""
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_current_timezone())
    return timezone.localtime(value).strftime(date_format)


def _request_context(blood_request):
    """Shared row/modal context for both dashboards."""
    return {
        'id': blood_request.id,
        'transaction_id': f'TXN-{blood_request.id:04d}',
        'hospital': blood_request.hospital_name,
        'address': blood_request.hospital_address,
        'relationship': blood_request.relationship,
        'blood_type': blood_request.blood_type.code,
        'num_donors_needed': blood_request.num_donors_needed,
        'urgency': blood_request.urgency,
        'urgent': blood_request.urgency == 'Urgent',
        'date': _local_datetime_text(blood_request.donation_time, '%b %d, %Y'),
        'at': _local_datetime_text(blood_request.donation_time, '%I:%M %p'),
        'expires_date': blood_request.deadline.strftime('%b %d, %Y'),
        'expires_at': '11:59 PM',
        'note': blood_request.note,
        'reschedule_date': (
            _local_datetime_text(blood_request.reschedule_date_time, '%b %d, %Y')
            if blood_request.reschedule_date_time else ''
        ),
        'reschedule_time': (
            _local_datetime_text(blood_request.reschedule_date_time, '%I:%M %p')
            if blood_request.reschedule_date_time else ''
        ),
        'reschedule_reason': blood_request.reschedule_reason,
        'reschedule_note': blood_request.reschedule_note,
        'reschedule_status': blood_request.reschedule_status,
        'reschedule_status_label': blood_request.get_reschedule_status_display() if blood_request.reschedule_status else '',
        'has_reschedule': bool(blood_request.reschedule_status),
        'can_respond_reschedule': (
            blood_request.reschedule_status == BloodRequest.RescheduleStatus.PENDING
        ),
        'reschedule_badge_label': {
            'pending': 'Pending Reschedule',
            'accepted': 'Reschedule Accepted',
            'rejected': 'Reschedule Rejected',
        }.get(blood_request.reschedule_status or '', ''),
        'original_date': (
            _local_datetime_text(
                blood_request.original_donation_time or blood_request.donation_time,
                '%b %d, %Y',
            )
        ),
        'original_time': (
            _local_datetime_text(
                blood_request.original_donation_time or blood_request.donation_time,
                '%I:%M %p',
            )
        ),
        'hospital_latitude': blood_request.hospital_latitude,
        'hospital_longitude': blood_request.hospital_longitude,
        'facebook': _channel(blood_request, 0, '#'),
        'phone': _channel(blood_request, 1),
        'status': blood_request.get_status_display(),
        'status_slug': blood_request.status,
    }


@login_required
def donor(request):
    """Handle donor actions and provide the data for donor.html and modal.html."""
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    
    account = getattr(request.user, 'account_profile', None)
    if account and account.account_status == AccountProfile.Status.INACTIVE:
        logout(request)
        messages.error(request, 'Your account has been deactivated.')
        return redirect('login')

    # Block users who have not completed registration verification
    if account and account.role in ('donor', 'requester'):
        reg = account.registration_status
        if reg == AccountProfile.RegistrationStatus.PENDING:
            return redirect('pending_verification')
        if reg == AccountProfile.RegistrationStatus.REJECTED:
            return redirect('registration_rejected')
        if reg == AccountProfile.RegistrationStatus.APPROVED and account.show_approval_page:
            return redirect('registration_approved')

    if not has_approved_role(request.user, AccountProfile.Role.DONOR):
        messages.warning(request, 'Your donor registration is awaiting admin approval.')
        return redirect(
            'requester_dashboard'
            if account and account.role == AccountProfile.Role.REQUESTER
            else 'home_page'
        )

    _expire_stale_requests()

    if not DonorProfile.objects.filter(user=request.user).exists():
        return redirect('register_donor')
    if account and account.role == AccountProfile.Role.REQUESTER and BloodRequest.objects.filter(
        requester=request.user,
        status__in=[BloodRequest.RequestStatus.PENDING, BloodRequest.RequestStatus.ACCEPTED],
    ).exists():
        messages.warning(request, 'Finish or cancel your active blood request before switching to Donor.')
        return redirect('home_page')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'toggle_availability':
            if not account or account.role != AccountProfile.Role.DONOR:
                messages.error(request, 'Only Donor accounts can change availability.')
                return redirect('profile_redirect')
            donor_profile = getattr(request.user, 'donor_profile', None)
            if donor_profile:
                if donor_profile.availability_status == 'available':
                    donor_profile.availability_status = 'unavailable'
                else:
                    donor_profile.availability_status = 'available'
                donor_profile.save(update_fields=['availability_status'])
                messages.success(
                    request,
                    f'You are now {donor_profile.get_availability_status_display().lower()}.',
                )
            return redirect(request.get_full_path())

        blood_request = BloodRequest.objects.filter(
            id=request.POST.get('request_id'), donor=request.user
        ).first()

        if blood_request is None:
            messages.error(request, 'That request could not be found.')
        elif blood_request.status != BloodRequest.RequestStatus.PENDING:
            messages.error(
                request,
                f'This request was already {blood_request.get_status_display().lower()}.',
            )
        elif blood_request.deadline < timezone.localdate():
            blood_request.status = BloodRequest.RequestStatus.EXPIRED
            blood_request.save(update_fields=['status', 'updated_at'])
            messages.error(request, 'This request has expired and can no longer be answered.')
        elif action == 'accept':
            blood_request.status = BloodRequest.RequestStatus.ACCEPTED
            blood_request.save(update_fields=['status', 'updated_at'])
            create_in_app_notification(
                blood_request.requester,
                AppNotification.Kind.SUCCESS,
                f'{account.full_name if account else request.user.get_username()} accepted your {blood_request.blood_type.code} blood request.',
                blood_request,
            )
            if email_requester_on_acceptance(blood_request):
                messages.success(request, 'Request accepted. We emailed the requester.')
            else:
                messages.warning(request, 'Request accepted, but we could not email the requester.')
        elif action == 'decline':
            blood_request.status = BloodRequest.RequestStatus.DECLINED
            blood_request.save(update_fields=['status', 'updated_at'])
            create_in_app_notification(
                blood_request.requester,
                AppNotification.Kind.DECLINED,
                f'Your {blood_request.blood_type.code} blood request was declined by the donor.',
                blood_request,
            )
            messages.success(request, 'Donation request declined.')
        elif action == 'reschedule':
            if blood_request.urgency == 'Urgent':
                messages.error(request, 'Urgent requests cannot be rescheduled.')
            elif blood_request.reschedule_status:
                messages.error(request, 'A reschedule request has already been submitted for this transaction.')
            else:
                proposed_date = request.POST.get('resched_date', '').strip()
                proposed_time = request.POST.get('resched_time', '').strip()
                reason = request.POST.get('resched_reason', '').strip()
                note = request.POST.get('resched_note', '').strip()
                try:
                    if not proposed_date or not proposed_time or not reason:
                        raise ValueError
                    proposed = datetime.fromisoformat(f'{proposed_date}T{proposed_time}')
                except ValueError:
                    proposed = None
                if proposed is None:
                    messages.error(request, 'Enter a valid new date, time, and reason.')
                else:
                    if timezone.is_naive(proposed):
                        proposed = timezone.make_aware(proposed, timezone.get_current_timezone())
                    if not blood_request.original_donation_time:
                        blood_request.original_donation_time = blood_request.donation_time
                    blood_request.reschedule_date_time = proposed
                    blood_request.reschedule_reason = reason
                    blood_request.reschedule_note = note
                    blood_request.reschedule_status = BloodRequest.RescheduleStatus.PENDING
                    blood_request.save(update_fields=[
                        'original_donation_time',
                        'reschedule_date_time',
                        'reschedule_reason',
                        'reschedule_note',
                        'reschedule_status',
                        'updated_at',
                    ])
                    create_in_app_notification(
                        blood_request.requester,
                        AppNotification.Kind.INFO,
                        f'The donor proposed a new time for your {blood_request.blood_type.code} blood request.',
                        blood_request,
                    )
                    if email_requester_on_reschedule(blood_request):
                        messages.success(request, 'Your new schedule was sent to the requester.')
                    else:
                        messages.success(request, 'Your new schedule was sent to the requester.')
        else:
            messages.error(request, 'Unknown action.')

        return redirect(request.get_full_path())

    all_requests = BloodRequest.objects.filter(donor=request.user).order_by('-created_at')

    blood_requests = []
    history_records = []

    for blood_request in all_requests:
        entry = _request_context(blood_request)
        account = getattr(blood_request.requester, 'account_profile', None)
        entry['name'] = account.full_name if account else blood_request.requester.get_username()
        entry['party_barangay'] = account.barangay if account else ''
        entry['avatar_url'] = account.profile_picture_data if (account and account.profile_picture_data) else ''
        entry['time'] = _time_ago(blood_request.created_at)
        entry['can_respond'] = blood_request.status == BloodRequest.RequestStatus.PENDING
        entry['can_reschedule'] = (
            entry['can_respond']
            and blood_request.urgency != 'Urgent'
            and not blood_request.reschedule_status
        )

        # Urgency status for Blood Requests: ONLY "URGENT!" or "NOT URGENT"
        is_urgent = (blood_request.urgency == 'Urgent')
        entry['urgent'] = is_urgent
        entry['urgency_label'] = '!URGENT!' if is_urgent else 'NOT URGENT'
        entry['urgency_class'] = 'is-urgent' if is_urgent else 'is-not-urgent'

        # Completion status for History of Records: ONLY "Complete" or "Incomplete"
        is_complete = (blood_request.status == BloodRequest.RequestStatus.COMPLETED)
        entry['is_complete'] = is_complete
        entry['history_label'] = 'Complete' if is_complete else 'Incomplete'
        entry['history_class'] = 'is-complete' if is_complete else 'is-incomplete'

        # Route to appropriate section:
        # Active/available requests belong in Blood Requests
        # Concluded requests (completed, declined, expired) belong in History of Records
        if blood_request.status in (BloodRequest.RequestStatus.PENDING, BloodRequest.RequestStatus.ACCEPTED):
            blood_requests.append(entry)
        else:
            history_records.append(entry)

    return render(request, 'dashboards/donor.html', {
        'profile': _profile(request, active_role='Donor'),
        'blood_requests': blood_requests,
        'history_records': history_records,
        # Keep backwards compatibility for any template referencing 'requests'
        'requests': blood_requests,
        'current_dashboard': 'donor',
        'can_manage_availability': bool(
            account and account.role == AccountProfile.Role.DONOR
        ),
    })


@login_required
def requester(request):
    """Handle requester cancellation and provide data for requester dashboard dialogs."""
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    
    account = getattr(request.user, 'account_profile', None)
    # Block users who have not completed registration verification
    if account and account.role in ('donor', 'requester'):
        reg = account.registration_status
        if reg == AccountProfile.RegistrationStatus.PENDING:
            return redirect('pending_verification')
        if reg == AccountProfile.RegistrationStatus.REJECTED:
            return redirect('registration_rejected')
        if reg == AccountProfile.RegistrationStatus.APPROVED and account.show_approval_page:
            return redirect('registration_approved')
    if account and account.account_status == AccountProfile.Status.INACTIVE:
        logout(request)
        messages.error(request, 'Your account has been deactivated.')
        return redirect('login')

    if not has_approved_role(request.user, AccountProfile.Role.REQUESTER):
        messages.warning(request, 'Your requester registration is awaiting admin approval.')
        return redirect(
            'donor_dashboard'
            if account and account.role == AccountProfile.Role.DONOR
            else 'home_page'
        )

    _expire_stale_requests()

    if not RequesterProfile.objects.filter(user=request.user).exists():
        return redirect('register_requester')
    if account and account.role == AccountProfile.Role.DONOR and BloodRequest.objects.filter(
        donor=request.user,
        status__in=[BloodRequest.RequestStatus.PENDING, BloodRequest.RequestStatus.ACCEPTED],
    ).exists():
        messages.warning(request, 'Finish or cancel your active donor request before switching to Requester.')
        return redirect('home_page')

    if request.method == 'POST':
        action = request.POST.get('action')
        blood_request = BloodRequest.objects.filter(
            id=request.POST.get('request_id'), requester=request.user
        ).first()

        if blood_request is None:
            messages.error(request, 'That request could not be found.')
        elif action == 'cancel':
            if blood_request.status != BloodRequest.RequestStatus.PENDING:
                messages.error(
                    request,
                    f'This request was already {blood_request.get_status_display().lower()}.',
                )
            else:
                create_in_app_notification(
                    blood_request.donor,
                    AppNotification.Kind.INFO,
                    f'The requester cancelled the {blood_request.blood_type.code} blood donation request for {blood_request.hospital_name}.',
                    blood_request,
                )
                blood_request.delete()
                messages.success(request, 'Request cancelled.')
        elif action == 'accept_reschedule':
            if blood_request.reschedule_status != BloodRequest.RescheduleStatus.PENDING:
                messages.error(request, 'This reschedule request is no longer pending.')
            elif not blood_request.reschedule_date_time:
                messages.error(request, 'No reschedule proposal was found.')
            else:
                if not blood_request.original_donation_time:
                    blood_request.original_donation_time = blood_request.donation_time
                blood_request.donation_time = blood_request.reschedule_date_time
                blood_request.reschedule_status = BloodRequest.RescheduleStatus.ACCEPTED
                blood_request.save(update_fields=[
                    'donation_time',
                    'original_donation_time',
                    'reschedule_status',
                    'updated_at',
                ])
                create_in_app_notification(
                    blood_request.donor,
                    AppNotification.Kind.SUCCESS,
                    f'The requester accepted your new schedule for the {blood_request.blood_type.code} donation.',
                    blood_request,
                )
                if email_donor_on_reschedule_accepted(blood_request):
                    messages.success(request, 'Reschedule accepted. The donor was notified.')
                else:
                    messages.success(request, 'Reschedule accepted.')
        elif action == 'reject_reschedule':
            if blood_request.reschedule_status != BloodRequest.RescheduleStatus.PENDING:
                messages.error(request, 'This reschedule request is no longer pending.')
            else:
                blood_request.reschedule_status = BloodRequest.RescheduleStatus.REJECTED
                blood_request.save(update_fields=['reschedule_status', 'updated_at'])
                create_in_app_notification(
                    blood_request.donor,
                    AppNotification.Kind.DECLINED,
                    f'The requester rejected your new schedule for the {blood_request.blood_type.code} donation.',
                    blood_request,
                )
                if email_donor_on_reschedule_rejected(blood_request):
                    messages.success(request, 'Reschedule rejected. The donor was notified.')
                else:
                    messages.success(request, 'Reschedule rejected.')
        else:
            messages.error(request, 'Unknown action.')

        return redirect(request.get_full_path())

    is_history_view = request.GET.get('view') == 'history'
    history_statuses = (
        BloodRequest.RequestStatus.COMPLETED,
        BloodRequest.RequestStatus.FAILED,
        BloodRequest.RequestStatus.EXPIRED,
    )
    sent_requests = BloodRequest.objects.filter(
        requester=request.user,
    ).select_related(
        'donor__account_profile',
        'blood_type',
    ).order_by('-created_at')
    if is_history_view:
        sent_requests = sent_requests.filter(status__in=history_statuses)
    else:
        sent_requests = sent_requests.exclude(status__in=history_statuses)

    formatted_statuses = []
    history_records = []
    for blood_request in sent_requests:
        entry = _request_context(blood_request)
        account = getattr(blood_request.donor, 'account_profile', None)
        entry['name'] = account.full_name if account else blood_request.donor.get_username()
        entry['party_barangay'] = account.barangay if account else ''
        entry['avatar_url'] = account.profile_picture_data if (account and account.profile_picture_data) else ''
        entry['donor_username'] = blood_request.donor.get_username()
        entry['donor_email'] = blood_request.donor.email
        entry['can_cancel'] = blood_request.status == BloodRequest.RequestStatus.PENDING
        if is_history_view:
            entry['record_date_time'] = timezone.localtime(
                blood_request.donation_time
            ).strftime('%b %d, %Y • %I:%M %p')
            entry['donor_name'] = entry['name']
            entry['failure_reason'] = blood_request.failure_reason
            entry['history_class'] = (
                'is-complete'
                if blood_request.status == BloodRequest.RequestStatus.COMPLETED
                else 'is-incomplete'
            )
            history_records.append(entry)
        else:
            entry['time'] = f'Request sent {_time_ago(blood_request.created_at)}'
            formatted_statuses.append(entry)

    # Reschedule info is embedded directly in each Blood Request row.
    return render(request, 'dashboards/requester.html', {
        'profile': _profile(request, active_role='Requester'),
        'statuses': formatted_statuses,
        'history_records': history_records,
        'is_history_view': is_history_view,
        'current_dashboard': 'requester',
    })


# ==========================================================================
# Profile & Settings Views (Donor and Requester)
# ==========================================================================

@login_required
def donor_profile(request):
    """Dedicated Profile page for Donor accounts."""
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    
    account = getattr(request.user, 'account_profile', None)
    if account and account.account_status == AccountProfile.Status.INACTIVE:
        logout(request)
        messages.error(request, 'Your account has been deactivated.')
        return redirect('login')
    
    profile_ctx = _get_profile_context(request)
    account = getattr(request.user, 'account_profile', None)
    return render(request, 'dashboards/profile.html', {
        'profile': profile_ctx,
        'is_donor': True,
        'is_profile_page': True,
        'current_dashboard': 'donor',
        'can_manage_availability': bool(account and account.role == AccountProfile.Role.DONOR),
    })

@login_required
def requester_profile(request):
    """Dedicated Profile page for Requester accounts."""
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    
    account = getattr(request.user, 'account_profile', None)
    if account and account.account_status == AccountProfile.Status.INACTIVE:
        logout(request)
        messages.error(request, 'Your account has been deactivated.')
        return redirect('login')
    
    return render(request, 'dashboards/profile.html', {
        'profile': _get_profile_context(request),
        'is_donor': False,
        'is_profile_page': True,
        'current_dashboard': 'requester',
    })


@login_required
def profile_redirect(request):
    """Role-aware redirection to the appropriate profile page."""
    if request.user.is_staff or request.user.is_superuser or (
        hasattr(request.user, 'account_profile') and request.user.account_profile.role == 'admin'
    ):
        return redirect('admin_dashboard')
    
    account = getattr(request.user, 'account_profile', None)
    if account and account.role == AccountProfile.Role.DONOR:
        return redirect('donor_profile')
    return redirect('requester_profile')


@login_required
def profile_edit(request):
    """Handle editing of personal profile information."""
    if request.method != 'POST':
        return redirect('profile_redirect')
    
    account = getattr(request.user, 'account_profile', None)
    if not account:
        messages.error(request, 'Account profile not found.')
        return redirect('profile_redirect')
    
    first_name = request.POST.get('first_name', '').strip()
    surname = request.POST.get('surname', '').strip()
    middle_initial = request.POST.get('middle_initial', '').strip()
    sex = request.POST.get('sex', '').strip()
    barangay = request.POST.get('barangay', '').strip()
    phone_number = request.POST.get('phone_number', '').strip()
    email = request.POST.get('email', '').strip().lower()
    birthdate_str = request.POST.get('birthdate', '').strip()
    pic_data = request.POST.get('profile_picture_data', '').strip()
    
    if not first_name or not surname:
        messages.error(request, 'First name and surname are required.')
        return redirect('profile_redirect')
    
    account.first_name = first_name
    account.surname = surname
    account.middle_initial = middle_initial
    name_parts = [first_name, middle_initial, surname]
    account.full_name = ' '.join(p for p in name_parts if p)
    account.sex = sex
    account.barangay = barangay
    account.phone_number = phone_number
    if pic_data:
        account.profile_picture_data = pic_data
    
    if birthdate_str:
        parsed_bday = parse_date(birthdate_str)
        if parsed_bday:
            account.birthdate = parsed_bday
    
    account.save()
    
    # If blood_type updated (applies to both donor and requester accounts)
    blood_type_code = request.POST.get('blood_type', '').strip()
    donor = getattr(request.user, 'donor_profile', None)
    if blood_type_code:
        bt = BloodType.objects.filter(code__iexact=blood_type_code).first()
        if bt:
            if donor:
                donor.blood_type = bt
                donor.save(update_fields=['blood_type'])
            else:
                DonorProfile.objects.create(
                    user=request.user,
                    blood_type=bt,
                    availability_status=DonorProfile.Availability.UNAVAILABLE,
                    eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
                )
    
    # Update email if changed and valid
    if email and email != request.user.email:
        User = get_user_model()
        if not User.objects.filter(email__iexact=email).exclude(id=request.user.id).exists():
            request.user.email = email
            request.user.username = email
            request.user.save(update_fields=['email', 'username'])
        else:
            messages.warning(request, 'Profile updated, but that email is already registered by another account.')
            return redirect('profile_redirect')
    
    messages.success(request, 'Profile updated successfully.')
    # Redirect back to the dashboard the user came from (not always their registered role).
    referer = request.META.get('HTTP_REFERER', '')
    if 'requester' in referer:
        return redirect('requester_dashboard')
    account_role = getattr(request.user, 'account_profile', None)
    if account_role and account_role.role == AccountProfile.Role.REQUESTER:
        return redirect('requester_dashboard')
    return redirect('donor_dashboard')


@login_required
def change_password(request):
    """Handle password change with Django built-in hashing."""
    if request.method != 'POST':
        return redirect('profile_redirect')
    
    current_pwd = request.POST.get('current_password', '')
    new_pwd = request.POST.get('new_password', '')
    confirm_pwd = request.POST.get('confirm_password', '')
    
    if not request.user.check_password(current_pwd):
        messages.error(request, 'Current password is incorrect.')
        return redirect('profile_redirect')
    
    if new_pwd != confirm_pwd:
        messages.error(request, 'New passwords do not match.')
        return redirect('profile_redirect')
    
    if len(new_pwd) < 8:
        messages.error(request, 'New password must be at least 8 characters long.')
        return redirect('profile_redirect')
    
    request.user.set_password(new_pwd)
    request.user.save()
    update_session_auth_hash(request, request.user)
    
    messages.success(request, 'Password changed successfully.')
    return redirect('profile_redirect')


@login_required
def deactivate_account(request):
    """Deactivate user account while preserving all records."""
    if request.method != 'POST':
        return redirect('profile_redirect')
    
    account = getattr(request.user, 'account_profile', None)
    if account:
        account.account_status = AccountProfile.Status.INACTIVE
        account.save(update_fields=['account_status'])
    
    logout(request)
    messages.success(request, 'Your account has been deactivated.')
    return redirect('login')


@login_required
def toggle_notification(request):
    """Toggle user push notification preference and persist to DB."""
    account = getattr(request.user, 'account_profile', None)
    if not account:
        return JsonResponse({'error': 'Profile not found'}, status=404)
    
    account.push_notification_enabled = not account.push_notification_enabled
    account.save(update_fields=['push_notification_enabled'])
    return JsonResponse({'success': True, 'enabled': account.push_notification_enabled})


@login_required
def notification_feed(request):
    """Return this user's saved dashboard alerts and unread state."""
    if request.method != 'GET':
        return JsonResponse({'error': 'GET required.'}, status=405)

    if request.GET.get('mark_read') == '1':
        AppNotification.objects.filter(
            user=request.user,
            read_at__isnull=True,
        ).update(read_at=timezone.now())

    items = list(AppNotification.objects.filter(user=request.user)[:50])
    has_unread = AppNotification.objects.filter(
        user=request.user,
        read_at__isnull=True,
    ).exists()
    payload = [
        {
            'id': item.pk,
            'kind': item.kind,
            'text': item.message,
            'created_at': item.created_at.isoformat(),
        }
        for item in items
    ]
    return JsonResponse({'notifications': payload, 'has_unread': has_unread})


@login_required
@require_POST
def clear_notifications(request):
    """Clear only the signed-in user's saved dashboard alerts."""
    AppNotification.objects.filter(user=request.user).delete()
    return JsonResponse({'success': True})


@login_required
@require_POST
def toggle_availability(request):
    """Toggle donor availability between Online (available) and Offline (unavailable)."""
    account = AccountProfile.objects.filter(user=request.user).first()
    if not account or account.role != AccountProfile.Role.DONOR:
        return JsonResponse({'success': False, 'error': 'Only donor accounts can change availability.'}, status=403)

    donor = DonorProfile.objects.filter(user=request.user).first()
    if not donor:
        return JsonResponse({'success': False, 'error': 'Donor profile not found.'}, status=404)

    status_param = request.POST.get('status')
    if status_param is None and request.body:
        try:
            body_data = json.loads(request.body.decode('utf-8'))
            if isinstance(body_data, dict):
                status_param = body_data.get('status')
                if status_param is None and 'is_available' in body_data:
                    status_param = 'available' if body_data['is_available'] else 'unavailable'
        except (ValueError, UnicodeDecodeError):
            pass

    if isinstance(status_param, bool):
        status_param = 'available' if status_param else 'unavailable'

    if status_param in ('available', 'online', 'true', 'True', '1'):
        donor.availability_status = DonorProfile.Availability.AVAILABLE
    elif status_param in ('unavailable', 'offline', 'false', 'False', '0'):
        donor.availability_status = DonorProfile.Availability.UNAVAILABLE
    else:
        return JsonResponse({'success': False, 'error': 'Choose Online or Offline availability.'}, status=400)

    donor.save(update_fields=['availability_status'])
    record_donor_activity(request.user)

    is_online = donor.is_online
    return JsonResponse({
        'success': True,
        'is_online': is_online,
        'is_available': is_online,
        'availability_status': donor.availability_status,
        'status_text': '🟢 Online' if is_online else '⚫ Offline',
    })
