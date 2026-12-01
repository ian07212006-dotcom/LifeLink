from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.models import AccountProfile, BloodRequest
from accounts.notifications import create_in_app_notification

# Each tab shows requests with one status; the tab name doubles as the badge class.
TAB_STATUS = {
    'pending': BloodRequest.RequestStatus.ACCEPTED,
    'completed': BloodRequest.RequestStatus.COMPLETED,
    'failed': BloodRequest.RequestStatus.FAILED,
}
TAB_BY_STATUS = {status: tab for tab, status in TAB_STATUS.items()}

FAILURE_REASONS = [
    "Failed Medical Screening",
    "Donor Did Not Arrive",
    "Temporary Medical Deferral",
    "Incomplete Medical Requirements",
    "Requester Did Not Arrive",
    "Patient's Condition Changed",
    "Request Already Fulfilled",
    "Blood Unit Failed Compatibility Testing",
    "Hospital Scheduling Conflict",
    "Equipment or Facility Issue",
    "Donation Postponed by Hospital",
]


@login_required
def hospital_dashboard(request):
    """Hospital personnel verify donations that donors accepted for their hospital."""
    personnel = getattr(request.user, 'hospital_personnel', None)
    if personnel is None:
        messages.error(request, 'Hospital personnel access only.')
        return redirect('login')

    account = getattr(request.user, 'account_profile', None)
    if account and account.account_status == AccountProfile.Status.INACTIVE:
        logout(request)
        messages.error(request, 'Your account has been deactivated.')
        return redirect('login')

    Status = BloodRequest.RequestStatus
    hospital_requests = BloodRequest.objects.filter(
        hospital_name__iexact=personnel.hospital_name,
    ).select_related(
        'requester__account_profile',
        'donor__account_profile',
        'donor__donor_profile',
        'blood_type',
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        blood_request = hospital_requests.filter(
            id=request.POST.get('request_id'),
            status=Status.ACCEPTED,
        ).first()

        if blood_request is None:
            messages.error(request, 'That transaction could not be found or was already verified.')
        elif action == 'success':
            with transaction.atomic():
                blood_request.status = Status.COMPLETED
                blood_request.save(update_fields=['status', 'updated_at'])
                donor_profile = getattr(blood_request.donor, 'donor_profile', None)
                if donor_profile:
                    donor_profile.last_donation_date = timezone.localdate()
                    donor_profile.save(update_fields=['last_donation_date'])
                create_in_app_notification(
                    blood_request.donor,
                    'complete',
                    f'The hospital confirmed your donation at {blood_request.hospital_name}.',
                    blood_request,
                )
                create_in_app_notification(
                    blood_request.requester,
                    'complete',
                    f'The hospital confirmed the donation for your request at {blood_request.hospital_name}.',
                    blood_request,
                )
            messages.success(request, 'Donation verified as successful.')
        elif action == 'failed':
            reason = request.POST.get('reason', '').strip()
            if not reason:
                messages.error(request, 'Enter the reason the donation failed.')
            else:
                blood_request.status = Status.FAILED
                blood_request.failure_reason = reason
                blood_request.save(update_fields=['status', 'failure_reason', 'updated_at'])
                create_in_app_notification(
                    blood_request.donor,
                    'declined',
                    f'The hospital could not confirm the donation at {blood_request.hospital_name}.',
                    blood_request,
                )
                create_in_app_notification(
                    blood_request.requester,
                    'declined',
                    f'The hospital could not confirm the donation for your request at {blood_request.hospital_name}.',
                    blood_request,
                )
                messages.success(request, 'Donation marked as failed.')
        else:
            messages.error(request, 'Unknown action.')

        return redirect('hospital_dashboard')

    active_tab = request.GET.get('tab', 'pending')
    if active_tab not in TAB_STATUS:
        active_tab = 'pending'

    pending_count = hospital_requests.filter(status=Status.ACCEPTED).count()

    # Pending: soonest scheduled donation first. Finished tabs: most recent first.
    ordering = 'donation_time' if active_tab == 'pending' else '-updated_at'
    transactions = hospital_requests.filter(status=TAB_STATUS[active_tab]).order_by(ordering)

    entries = []
    for r in transactions:
        donor_account = getattr(r.donor, 'account_profile', None)
        requester_account = getattr(r.requester, 'account_profile', None)
        entries.append({
            'id': r.id,
            'txn': f'TXN-{r.id:04d}',
            'donor_name': donor_account.full_name if donor_account else r.donor.get_username(),
            'donor_avatar': donor_account.profile_picture_data if donor_account else '',
            'requester_name': requester_account.full_name if requester_account else r.requester.get_username(),
            'requester_avatar': requester_account.profile_picture_data if requester_account else '',
            'blood_type': r.blood_type.code,
            'scheduled': timezone.localtime(r.donation_time).strftime('%b %d, %Y %I:%M %p'),
            'status': 'Pending Verification' if r.status == Status.ACCEPTED else r.get_status_display(),
            'tag': TAB_BY_STATUS[r.status],
            'failure_reason': r.failure_reason,
            'can_verify': r.status == Status.ACCEPTED,
        })

    return render(request, 'hospitalpersonnel_portal/dashboard.html', {
        'personnel': personnel,
        'account': account,
        'entries': entries,
        'active_tab': active_tab,
        'pending_count': pending_count,
        'failure_reasons': FAILURE_REASONS,
    })
