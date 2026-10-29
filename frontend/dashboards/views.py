from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.models import AccountProfile, BloodRequest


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


def _profile(request):
    """Sidebar details for the signed-in user instead of the sample values."""
    account = AccountProfile.objects.filter(user=request.user).first()
    profile = {
        'name': account.full_name if account else request.user.get_username(),
        'role': account.get_role_display() if account else 'Account',
        'barangay': account.barangay if account else '',
        'phone_number': account.phone_number if account else '',
        'email': request.user.email or request.user.get_username(),
    }
    donor = getattr(request.user, 'donor_profile', None)
    if donor is not None:
        profile['blood_type'] = donor.blood_type.code
        profile['available'] = donor.availability_status == 'available'
        profile['availability_label'] = (
            'AVAILABLE' if donor.availability_status == 'available' else 'UNAVAILABLE'
        )
        profile['eligibility'] = donor.get_eligibility_status_display()
        profile['last_donation'] = (
            donor.last_donation_date.strftime('%b %d, %Y') if donor.last_donation_date else 'None yet'
        )
    return profile


def _channel(blood_request, index, default='N/A'):
    channels = blood_request.communication_channels or []
    if index < len(channels):
        return channels[index]
    return default


def _request_context(blood_request):
    """Shared row/modal context for both dashboards."""
    return {
        'id': blood_request.id,
        'hospital': blood_request.hospital_name,
        'address': blood_request.hospital_address,
        'relationship': blood_request.relationship,
        'blood_type': blood_request.blood_type.code,
        'urgency': blood_request.urgency,
        'urgent': blood_request.urgency == 'Urgent',
        'date': blood_request.donation_time.strftime('%b %d, %Y'),
        'at': blood_request.donation_time.strftime('%I:%M %p'),
        'expires_date': blood_request.deadline.strftime('%b %d, %Y'),
        'expires_at': '11:59 PM',
        'note': blood_request.note,
        'reschedule_date': (
            blood_request.reschedule_date_time.strftime('%b %d, %Y')
            if blood_request.reschedule_date_time else ''
        ),
        'reschedule_time': (
            blood_request.reschedule_date_time.strftime('%I:%M %p')
            if blood_request.reschedule_date_time else ''
        ),
        'reschedule_reason': blood_request.reschedule_reason,
        'reschedule_note': blood_request.reschedule_note,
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
    _expire_stale_requests()

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'toggle_availability':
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
            messages.success(request, 'Donation request accepted. The requester can now see your response.')
        elif action == 'decline':
            blood_request.status = BloodRequest.RequestStatus.DECLINED
            blood_request.save(update_fields=['status', 'updated_at'])
            messages.success(request, 'Donation request declined.')
        elif action == 'reschedule':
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
                blood_request.reschedule_date_time = proposed
                blood_request.reschedule_reason = reason
                blood_request.reschedule_note = note
                blood_request.save(update_fields=[
                    'reschedule_date_time',
                    'reschedule_reason',
                    'reschedule_note',
                    'updated_at',
                ])
                messages.success(request, 'Your new schedule was sent to the requester.')
        else:
            messages.error(request, 'Unknown action.')

        return redirect(request.get_full_path())

    all_requests = BloodRequest.objects.filter(donor=request.user).order_by('-created_at')

    formatted_requests = []
    for blood_request in all_requests:
        entry = _request_context(blood_request)
        account = getattr(blood_request.requester, 'account_profile', None)
        entry['name'] = account.full_name if account else blood_request.requester.get_username()
        entry['party_barangay'] = account.barangay if account else ''
        entry['time'] = f'Received {_time_ago(blood_request.created_at)}'
        entry['can_respond'] = blood_request.status == BloodRequest.RequestStatus.PENDING
        formatted_requests.append(entry)

    return render(request, 'dashboards/donor.html', {
        'profile': _profile(request),
        'requests': formatted_requests,
    })


@login_required
def requester(request):
    """Handle requester cancellation and provide data for requester dashboard dialogs."""
    _expire_stale_requests()

    if request.method == 'POST':
        action = request.POST.get('action')
        blood_request = BloodRequest.objects.filter(
            id=request.POST.get('request_id'), requester=request.user
        ).first()

        if blood_request is None:
            messages.error(request, 'That request could not be found.')
        elif action != 'cancel':
            messages.error(request, 'Unknown action.')
        elif blood_request.status != BloodRequest.RequestStatus.PENDING:
            messages.error(
                request,
                f'This request was already {blood_request.get_status_display().lower()}.',
            )
        else:
            blood_request.delete()
            messages.success(request, 'Request cancelled.')

        return redirect(request.get_full_path())

    sent_requests = BloodRequest.objects.filter(requester=request.user).order_by('-created_at')

    formatted_statuses = []
    for blood_request in sent_requests:
        entry = _request_context(blood_request)
        account = getattr(blood_request.donor, 'account_profile', None)
        entry['name'] = account.full_name if account else blood_request.donor.get_username()
        entry['party_barangay'] = account.barangay if account else ''
        entry['time'] = f'Request sent {_time_ago(blood_request.created_at)}'
        entry['can_cancel'] = blood_request.status == BloodRequest.RequestStatus.PENDING
        formatted_statuses.append(entry)

    return render(request, 'dashboards/requester.html', {
        'profile': _profile(request),
        'statuses': formatted_statuses,
    })
