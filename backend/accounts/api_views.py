import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.http import require_http_methods

from .geocoding import geocode_hospital
from .models import (
    AccountProfile, AppNotification, BloodRequest, BloodType, DonorApplication, DonorProfile,
    RequesterProfile,
)
from .notifications import create_in_app_notification, email_requester_on_acceptance
from .services import has_approved_role
from .sms import SMSDeliveryError, send_sms

# Red-cell compatibility mapping: which donor types can give to a needed type.
COMPATIBLE_DONOR_TYPES = {
    'O-': ['O-'],
    'O+': ['O-', 'O+'],
    'A-': ['O-', 'A-'],
    'A+': ['O-', 'O+', 'A-', 'A+'],
    'B-': ['O-', 'B-'],
    'B+': ['O-', 'O+', 'B-', 'B+'],
    'AB-': ['O-', 'A-', 'B-', 'AB-'],
    'AB+': ['O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+'],
}

URGENCY_LEVELS = ('Urgent', 'Not Urgent')


def _as_aware(value):
    """Turn a naive datetime from the browser into a timezone-aware one."""
    if value is None:
        return None
    if timezone.is_naive(value):
        return timezone.make_aware(value, timezone.get_current_timezone())
    return value


def _expire_stale_requests():
    """Requests past their deadline can no longer be acted on."""
    BloodRequest.objects.filter(
        status=BloodRequest.RequestStatus.PENDING,
        deadline__lt=timezone.localdate(),
    ).update(status=BloodRequest.RequestStatus.EXPIRED)


@login_required
@require_http_methods(['GET'])
def match_donors(request):
    """Return donors compatible with the requested blood type.

    Only donors that are available and outside the donation cooldown are
    returned, and anyone who already has a pending request from this
    requester is filtered out so the same donor cannot be pinged twice.
    """
    account = getattr(request.user, 'account_profile', None)
    if (
        not account
        or account.account_status != AccountProfile.Status.ACTIVE
        or not has_approved_role(request.user, AccountProfile.Role.REQUESTER)
        or not RequesterProfile.objects.filter(user=request.user).exists()
    ):
        return JsonResponse({'error': 'An approved requester profile is required.'}, status=403)

    _expire_stale_requests()

    raw_code = request.GET.get('blood_type') or ''
    if raw_code.endswith(' '):
        raw_code = raw_code.rstrip() + '+'
    blood_type_code = raw_code.strip()
    if not blood_type_code:
        return JsonResponse({'error': 'blood_type is required.'}, status=400)
    if blood_type_code not in COMPATIBLE_DONOR_TYPES:
        return JsonResponse({'error': f'Unknown blood type "{blood_type_code}".'}, status=400)

    hospital_name = (request.GET.get('hospital') or '').strip()

    already_requested = BloodRequest.objects.filter(
        requester=request.user,
        status__in=[
            BloodRequest.RequestStatus.PENDING,
            BloodRequest.RequestStatus.ACCEPTED,
        ],
    ).values_list('donor_id', flat=True)

    donors = (
        DonorProfile.objects.filter(
            blood_type__code__in=COMPATIBLE_DONOR_TYPES[blood_type_code],
            availability_status=DonorProfile.Availability.AVAILABLE,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
            user__account_profile__role=AccountProfile.Role.DONOR,
            user__account_profile__account_status=AccountProfile.Status.ACTIVE,
            user__account_profile__registration_status=AccountProfile.RegistrationStatus.APPROVED,
            user__donor_applications__application_role=AccountProfile.Role.DONOR,
            user__donor_applications__status=DonorApplication.ApplicationStatus.APPROVED,
        )
        .exclude(user=request.user)
        .exclude(user_id__in=list(already_requested))
        .select_related('user', 'blood_type', 'user__account_profile')
        .distinct()
    )

    matches = []
    for donor in donors:
        account = getattr(donor.user, 'account_profile', None)
        if (
            account is None
            or account.role != AccountProfile.Role.DONOR
            or account.account_status != AccountProfile.Status.ACTIVE
        ):
            continue
        matches.append({
            'id': donor.user_id,
            'name': account.full_name,
            'blood_type': donor.blood_type.code,
            'barangay': account.barangay or 'Barangay not set',
            'available': donor.availability_status == DonorProfile.Availability.AVAILABLE,
            'last_donation': (
                donor.last_donation_date.strftime('%b %d, %Y')
                if donor.last_donation_date else 'No record yet'
            ),
            'latitude': donor.latitude,
            'longitude': donor.longitude,
            'avatar': account.profile_picture_data if (account and account.profile_picture_data) else '',
        })

    # Donors near the hospital's barangay are listed first.
    hospital_barangay = ''
    if hospital_name:
        hospital_barangay = hospital_name.split('Hospital')[0].strip().lower()

    def sort_key(donor):
        same_area = hospital_barangay and hospital_barangay in donor['barangay'].lower()
        return (0 if same_area else 1, donor['name'].lower())

    matches.sort(key=sort_key)
    return JsonResponse({'donors': matches})


@login_required
@require_http_methods(['GET'])
def hospital_coordinates(request):
    """Resolve a hospital name to coordinates so the form can preview it.

    Called once after the requester picks a hospital, never while typing.
    Coordinates already saved with one of this requester's blood requests are
    reused, which keeps Nominatim traffic down; only hospitals that have never
    been saved are geocoded. A hospital that cannot be found reports having no
    coordinates instead of an invented location.
    """
    name = (request.GET.get('name') or '').strip()
    if not name:
        return JsonResponse({'error': 'A hospital name is required.'}, status=400)

    saved = (
        BloodRequest.objects.filter(
            requester=request.user,
            hospital_name=name,
            hospital_latitude__isnull=False,
            hospital_longitude__isnull=False,
        )
        .order_by('-created_at')
        .first()
    )
    if saved is not None:
        return JsonResponse({
            'name': name,
            'latitude': saved.hospital_latitude,
            'longitude': saved.hospital_longitude,
            'display_name': saved.hospital_address,
            'source': 'saved',
        })

    location = geocode_hospital(name)
    if location is None:
        return JsonResponse(
            {'error': f'No coordinates were found for "{name}".'},
            status=404,
        )

    latitude, longitude, display_name = location
    return JsonResponse({
        'name': name,
        'latitude': latitude,
        'longitude': longitude,
        'display_name': display_name,
        'source': 'geocoded',
    })


@login_required
@require_http_methods(['POST'])
def create_request(request):
    """Validate requester form data and persist one request per selected donor."""
    _expire_stale_requests()

    account = getattr(request.user, 'account_profile', None)
    if (
        account is None
        or account.account_status != AccountProfile.Status.ACTIVE
        or account.role not in (AccountProfile.Role.REQUESTER, AccountProfile.Role.DONOR)
        or not has_approved_role(request.user, AccountProfile.Role.REQUESTER)
        or not RequesterProfile.objects.filter(user=request.user).exists()
    ):
        return JsonResponse({'error': 'An active account with an approved requester profile is required.'}, status=403)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Request body must be a JSON object.'}, status=400)

    errors = {}

    blood_type = None
    blood_type_code = (data.get('blood_type') or '').strip()
    if not blood_type_code:
        errors['blood_type'] = 'Blood type is required.'
    else:
        blood_type = BloodType.objects.filter(code=blood_type_code).first()
        if blood_type is None:
            errors['blood_type'] = f'Unknown blood type "{blood_type_code}".'

    hospital_name = (data.get('hospital_name') or '').strip()
    if not hospital_name:
        errors['hospital_name'] = 'Hospital name is required.'

    hospital_address = (data.get('hospital_address') or '').strip()
    if not hospital_address:
        errors['hospital_address'] = 'Hospital address is required.'

    relationship = (data.get('relationship') or '').strip()
    if not relationship:
        errors['relationship'] = 'Relationship to the patient is required.'

    urgency = (data.get('urgency') or '').strip()
    if urgency not in URGENCY_LEVELS:
        errors['urgency'] = 'Choose either "Urgent" or "Not Urgent".'

    donation_time = parse_datetime(str(data.get('donation_time') or '').strip())
    if donation_time is None:
        errors['donation_time'] = 'Enter a valid donation date and time.'

    deadline = parse_date(str(data.get('deadline') or '').strip())
    if deadline is None:
        errors['deadline'] = 'Enter a valid deadline date.'
    elif deadline < timezone.localdate():
        errors['deadline'] = 'The deadline cannot be in the past.'

    channels = [c.strip() for c in (data.get('communication_channels') or []) if isinstance(c, str) and c.strip()]
    if not channels:
        errors['communication_channels'] = 'Add at least one communication channel.'

    try:
        num_donors_needed = int(data.get('num_donors_needed', 1))
    except (TypeError, ValueError):
        num_donors_needed = 0
    if num_donors_needed < 1:
        errors['num_donors_needed'] = 'Number of donors must be at least 1.'

    raw_donor_ids = data.get('donor_ids')
    if not isinstance(raw_donor_ids, list) or not raw_donor_ids:
        errors['donor_ids'] = 'Select at least one donor.'
        donor_ids = []
    else:
        donor_ids = []
        for value in raw_donor_ids:
            try:
                donor_ids.append(int(value))
            except (TypeError, ValueError):
                errors['donor_ids'] = 'Donor ids must be numbers.'
                break

    if errors:
        return JsonResponse({'error': 'Please correct the highlighted fields.', 'fields': errors}, status=400)

    # Resolve the hospital once, then reuse the same coordinates for every
    # donor in this submission. A hospital that cannot be geocoded is stored
    # without coordinates instead of blocking the request.
    hospital_location = geocode_hospital(hospital_name)
    hospital_latitude = hospital_location[0] if hospital_location else None
    hospital_longitude = hospital_location[1] if hospital_location else None

    skipped = []
    valid_donors = list(
        DonorProfile.objects.filter(user_id__in=donor_ids)
        .filter(
            availability_status=DonorProfile.Availability.AVAILABLE,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
            user__account_profile__role=AccountProfile.Role.DONOR,
            user__account_profile__account_status=AccountProfile.Status.ACTIVE,
            user__account_profile__registration_status=AccountProfile.RegistrationStatus.APPROVED,
            user__donor_applications__application_role=AccountProfile.Role.DONOR,
            user__donor_applications__status=DonorApplication.ApplicationStatus.APPROVED,
        )
        .exclude(user=request.user)
        .select_related('user', 'user__account_profile')
        .distinct()
    )
    valid_donor_ids = {donor.user_id for donor in valid_donors}
    for donor_id in set(donor_ids) - valid_donor_ids:
        skipped.append({
            'donor_id': donor_id,
            'reason': 'Donor is no longer active, available, or eligible.',
        })
    if not valid_donors:
        return JsonResponse({
            'error': 'None of the selected donors are currently active, available, and eligible.',
            'skipped': skipped,
        }, status=400)

    created_ids = []
    sms_sent = 0
    sms_errors = []
    for donor in valid_donors:
        donor_id = donor.user_id
        duplicate = BloodRequest.objects.filter(
            requester=request.user,
            donor_id=donor_id,
            status__in=[
                BloodRequest.RequestStatus.PENDING,
                BloodRequest.RequestStatus.ACCEPTED,
            ],
        ).exists()
        if duplicate:
            skipped.append({'donor_id': donor_id, 'reason': 'An active request was already sent.'})
            continue
        blood_request = BloodRequest.objects.create(
            requester=request.user,
            donor_id=donor_id,
            hospital_name=hospital_name,
            hospital_address=hospital_address,
            hospital_latitude=hospital_latitude,
            hospital_longitude=hospital_longitude,
            relationship=relationship,
            blood_type=blood_type,
            urgency=urgency,
            donation_time=_as_aware(donation_time),
            deadline=deadline,
            num_donors_needed=num_donors_needed,
            note=(data.get('note') or '').strip(),
            communication_channels=channels,
        )
        created_ids.append(blood_request.id)
        requester_name = account.full_name if account else request.user.get_username()
        create_in_app_notification(
            donor.user,
            AppNotification.Kind.REQUEST,
            f'{requester_name} sent you a {blood_type.code} blood donation request for {hospital_name}.',
            blood_request,
        )
        donor_account = getattr(donor.user, 'account_profile', None)
        if donor_account and donor_account.phone_number:
            try:
                send_sms(
                    donor_account.phone_number,
                    f"LifeLink: A {blood_type.code} blood donation request is waiting for you at {hospital_name}. Please sign in to review and respond.",
                )
                sms_sent += 1
            except (SMSDeliveryError, ValueError) as exc:
                sms_errors.append({'request_id': blood_request.id, 'error': str(exc)})

    if not created_ids:
        return JsonResponse({
            'error': 'Those donors already have an active request from you.',
            'skipped': skipped,
        }, status=409)

    return JsonResponse({
        'message': f'Request sent to {len(created_ids)} donor(s).',
        'request_ids': created_ids,
        'skipped': skipped,
        'sms_sent': sms_sent,
        'sms_errors': sms_errors,
    }, status=201)


@login_required
@require_http_methods(['GET'])
def get_received_requests(request):
    """Return request data for the signed-in donor's received-requests list."""
    account = getattr(request.user, 'account_profile', None)
    if (
        not account
        or account.account_status != AccountProfile.Status.ACTIVE
        or not has_approved_role(request.user, AccountProfile.Role.DONOR)
        or not DonorProfile.objects.filter(user=request.user).exists()
    ):
        return JsonResponse({'error': 'An approved donor profile is required.'}, status=403)

    _expire_stale_requests()
    requests = (
        BloodRequest.objects.filter(donor=request.user)
        .select_related('requester', 'requester__account_profile', 'blood_type')
    )
    data = []
    for blood_request in requests:
        account = getattr(blood_request.requester, 'account_profile', None)
        data.append({
            'id': blood_request.id,
            'requester_name': account.full_name if account else blood_request.requester.get_username(),
            'requester_barangay': account.barangay if account else '',
            'hospital': blood_request.hospital_name,
            'address': blood_request.hospital_address,
            'relationship': blood_request.relationship,
            'blood_type': blood_request.blood_type.code,
            'urgency': blood_request.urgency,
            'status': blood_request.status,
            'donation_time': blood_request.donation_time.isoformat(),
            'deadline': blood_request.deadline.isoformat(),
            'note': blood_request.note,
            'communication_channels': blood_request.communication_channels,
            'created_at': blood_request.created_at.isoformat(),
        })
    return JsonResponse({'requests': data})


@login_required
@require_http_methods(['POST'])
def update_request_action(request, request_id):
    """Process API accept/decline actions for the request's assigned donor."""
    account = getattr(request.user, 'account_profile', None)
    if (
        not account
        or account.account_status != AccountProfile.Status.ACTIVE
        or not has_approved_role(request.user, AccountProfile.Role.DONOR)
        or not DonorProfile.objects.filter(user=request.user).exists()
    ):
        return JsonResponse({'error': 'An active account with an approved donor profile is required.'}, status=403)

    _expire_stale_requests()

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)

    action = (data.get('action') or '').strip()
    if action not in ('accept', 'decline'):
        return JsonResponse({'error': 'Invalid action.'}, status=400)

    blood_request = get_object_or_404(BloodRequest, id=request_id, donor=request.user)

    if blood_request.deadline < timezone.localdate():
        blood_request.status = BloodRequest.RequestStatus.EXPIRED
        blood_request.save(update_fields=['status', 'updated_at'])
        return JsonResponse({'error': 'This request has expired.'}, status=409)

    if blood_request.status != BloodRequest.RequestStatus.PENDING:
        return JsonResponse(
            {'error': f'This request was already {blood_request.status}.', 'status': blood_request.status},
            status=409,
        )

    blood_request.status = (
        BloodRequest.RequestStatus.ACCEPTED
        if action == 'accept' else BloodRequest.RequestStatus.DECLINED
    )
    blood_request.save(update_fields=['status', 'updated_at'])
    donor_account = getattr(blood_request.donor, 'account_profile', None)
    donor_name = donor_account.full_name if donor_account else blood_request.donor.get_username()
    if action == 'accept':
        create_in_app_notification(
            blood_request.requester,
            AppNotification.Kind.SUCCESS,
            f'{donor_name} accepted your {blood_request.blood_type.code} blood request.',
            blood_request,
        )
    else:
        create_in_app_notification(
            blood_request.requester,
            AppNotification.Kind.DECLINED,
            f'Your {blood_request.blood_type.code} blood request was declined by the donor.',
            blood_request,
        )
    email_sent = (
        email_requester_on_acceptance(blood_request)
        if action == 'accept' else None
    )
    return JsonResponse({
        'message': f'Request {("accepted" if action == "accept" else "declined")}.',
        'status': blood_request.status,
        'email_sent': email_sent,
    })
