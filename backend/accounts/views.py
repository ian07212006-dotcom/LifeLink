import json
from calendar import monthrange
from datetime import date

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils.dateparse import parse_date
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import (
    AccountProfile,
    Barangay,
    BloodType,
    DonorProfile,
    DonorApplication,
    RequesterProfile,
)


def add_months(day, months):
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


@require_http_methods(['POST'])
def register(request):
    """Create a shared LifeLink account and its initial requester/donor role."""
    if 'application/json' not in request.headers.get('Content-Type', '').lower():
        return JsonResponse(
            {'error': {'code': 'unsupported_media_type', 'message': 'Send the request as application/json.'}},
            status=415,
        )

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {'error': {'code': 'invalid_json', 'message': 'Request body must contain valid JSON.'}},
            status=400,
        )
    if not isinstance(payload, dict):
        return JsonResponse(
            {'error': {'code': 'invalid_payload', 'message': 'JSON body must be an object.'}},
            status=400,
        )

    # Security check: Ensure email verification was completed prior to registration
    verified_email = request.session.get('signup_verified_email') or request.session.get('signup_email')
    payload_email = payload.get('email', '')
    if not isinstance(payload_email, str):
        return JsonResponse(
            {'error': {'code': 'validation_error', 'fields': {'email': ['Enter a valid email address.']}}},
            status=400,
        )
    req_email = (payload_email or verified_email or '').strip().lower()
    if (
        not request.session.get('signup_verified')
        or not verified_email
        or (payload_email and verified_email.strip().lower() != payload_email.strip().lower())
    ):
        return JsonResponse(
            {'error': {'code': 'unverified_email', 'message': 'Please verify your email address before creating an account.'}},
            status=403,
        )

    first_name = payload.get('first_name', '')
    surname = payload.get('surname', '')
    middle_initial = payload.get('middle_initial', '')
    full_name = payload.get('full_name', '')
    if not full_name:
        name_parts = [p.strip() for p in [first_name, middle_initial, surname] if isinstance(p, str) and p.strip()]
        full_name = ' '.join(name_parts)

    birthdate_str = payload.get('birthdate', '')
    sex = payload.get('sex', '') or payload.get('gender', 'Male')
    email = req_email
    phone_number = payload.get('phone_number', '') or payload.get('phone', '')
    barangay = payload.get('barangay', '')
    password = payload.get('password', '') or request.session.get('signup_password', '')
    raw_username = payload.get('username', '')
    username = raw_username.strip() if isinstance(raw_username, str) else ''
    raw_role = payload.get('role', 'donor')
    role = raw_role.strip().lower() if isinstance(raw_role, str) else ''
    errors = {}
    if raw_username and not isinstance(raw_username, str):
        errors['username'] = ['Enter a valid username.']
    if not isinstance(raw_role, str):
        errors['role'] = ['Choose donor or requester.']
    role = role or ('donor' if isinstance(raw_role, str) else '')
    session_username = request.session.get('signup_username', '')
    if not username and isinstance(session_username, str):
        username = session_username.strip()

    for field, value in {
        'full_name': full_name,
        'email': email,
        'phone_number': phone_number,
        'barangay': barangay,
        'password': password,
    }.items():
        if not isinstance(value, str) or not value.strip():
            errors[field] = ['This field is required.']

    if errors:
        return JsonResponse({'error': {'code': 'validation_error', 'fields': errors}}, status=400)

    full_name = full_name.strip()
    email = email.strip().lower()
    phone_number = phone_number.strip()
    barangay = barangay.strip()

    if len(full_name) > 150:
        errors['full_name'] = ['Must be 150 characters or fewer.']
    if len(email) > 150:
        errors['email'] = ['Must be 150 characters or fewer.']
    if len(phone_number) > 30:
        errors['phone_number'] = ['Must be 30 characters or fewer.']
    if len(barangay) > 100:
        errors['barangay'] = ['Must be 100 characters or fewer.']
    if role not in (AccountProfile.Role.DONOR, AccountProfile.Role.REQUESTER):
        errors['role'] = ['Choose donor or requester.']

    parsed_bday = None
    if not isinstance(birthdate_str, str) or not birthdate_str.strip():
        errors['birthdate'] = ['This field is required.']
    else:
        parsed_bday = parse_date(birthdate_str.strip())
        if parsed_bday is None:
            errors['birthdate'] = ['Enter a valid birthdate using YYYY-MM-DD.']
        elif parsed_bday > timezone.localdate():
            errors['birthdate'] = ['Birthdate cannot be in the future.']

    requester_profile_data = None
    donor_profile_data = None
    if role == AccountProfile.Role.REQUESTER:
        requester_type = payload.get('requester_type', '') or 'patient'
        relationship = payload.get('relationship_to_patient', '')
        if not isinstance(requester_type, str) or requester_type not in RequesterProfile.RequesterType.values:
            errors['requester_type'] = ['Choose patient or representative.']
        if not isinstance(relationship, str):
            relationship = ''
        else:
            relationship = relationship.strip()
            if len(relationship) > 100:
                errors['relationship_to_patient'] = ['Must be 100 characters or fewer.']
            if requester_type == RequesterProfile.RequesterType.REPRESENTATIVE and not relationship:
                errors['relationship_to_patient'] = ['Enter the requester’s relationship to the patient.']
        requester_profile_data = {
            'requester_type': requester_type,
            'relationship_to_patient': relationship,
        }
    elif role == AccountProfile.Role.DONOR:
        blood_type_id = payload.get('blood_type_id')
        availability = payload.get('availability_status', DonorProfile.Availability.AVAILABLE)
        raw_last_donation = payload.get('last_donation_date', '')
        last_donation_date = None

        try:
            blood_type_id = int(blood_type_id) if blood_type_id else None
            blood_type = BloodType.objects.filter(pk=blood_type_id).first() if blood_type_id else None
        except (TypeError, ValueError):
            blood_type = None
        if not blood_type:
            errors['blood_type_id'] = ['Choose a valid blood type.']

        if not isinstance(availability, str) or availability not in DonorProfile.Availability.values:
            errors['availability_status'] = ['Choose either "available" or "unavailable".']
        if raw_last_donation in (None, ''):
            last_donation_date = None
        elif not isinstance(raw_last_donation, str) or (last_donation_date := parse_date(raw_last_donation)) is None:
            errors['last_donation_date'] = ['Use YYYY-MM-DD, or leave this field empty.']
        elif last_donation_date > date.today():
            errors['last_donation_date'] = ['The last donation date cannot be in the future.']

        donor_profile_data = {
            'blood_type': blood_type,
            'availability_status': availability,
            'last_donation_date': last_donation_date,
        }

    User = get_user_model()
    try:
        User._meta.get_field('email').clean(email, None)
    except ValidationError as exc:
        errors['email'] = exc.messages
    if email and User.objects.filter(email__iexact=email).exists():
        errors['email'] = [
            'This email is already registered. Log in to that account, then choose Register As to apply for the other role.'
        ]
    final_username = username or email
    if final_username and User.objects.filter(username__iexact=final_username).exists():
        errors['username'] = ['This username is already taken. Please choose another one.']
    if isinstance(password, str) and password:
        try:
            password_validation.validate_password(password)
        except ValidationError as exc:
            errors['password'] = exc.messages

    if errors:
        return JsonResponse({'error': {'code': 'validation_error', 'fields': errors}}, status=400)

    try:
        with transaction.atomic():
            user = User.objects.create_user(
                username=final_username,
                email=email,
                password=password,
            )
            # Split full_name if first_name / surname not explicitly sent
            fname = first_name.strip() if isinstance(first_name, str) else ''
            sname = surname.strip() if isinstance(surname, str) else ''
            mi = middle_initial.strip() if isinstance(middle_initial, str) else ''
            if not fname or not sname:
                parts = full_name.split()
                if len(parts) == 1:
                    fname = parts[0]
                elif len(parts) == 2:
                    fname = parts[0]
                    sname = parts[1]
                elif len(parts) >= 3:
                    fname = parts[0]
                    mi = parts[1]
                    sname = ' '.join(parts[2:])

            profile = AccountProfile.objects.create(
                user=user,
                full_name=full_name,
                first_name=fname,
                surname=sname,
                middle_initial=mi,
                sex=sex.strip() if isinstance(sex, str) and sex.strip() else 'Male',
                birthdate=parsed_bday,
                phone_number=phone_number,
                barangay=barangay,
                role=role,
                registration_status=AccountProfile.RegistrationStatus.PENDING,
            )
            if role == AccountProfile.Role.REQUESTER:
                req_data = requester_profile_data or {
                    'requester_type': RequesterProfile.RequesterType.PATIENT,
                    'relationship_to_patient': '',
                }
                RequesterProfile.objects.create(user=user, **req_data)
                # Create a role application for requester registrations
                DonorApplication.objects.create(
                    user=user,
                    application_role=AccountProfile.Role.REQUESTER,
                    full_name=profile.full_name,
                    formatted_name=profile.full_name,
                    sex=profile.sex or 'Male',
                    date_born=parsed_bday.isoformat() if parsed_bday else '',
                    email=user.email,
                    phone_number=profile.phone_number,
                    blood_type=None,
                    barangay=profile.barangay,
                )
            elif role == AccountProfile.Role.DONOR:
                # Donor-only columns differ in the older Supabase schema; avoid
                # touching that table for requester signups.
                resolved_blood_type = donor_profile_data['blood_type']
                DonorProfile.objects.create(
                    user=user,
                    blood_type=resolved_blood_type,
                    # Keep new donors out of matching until an admin approves them.
                    availability_status=DonorProfile.Availability.UNAVAILABLE,
                    eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
                    last_donation_date=donor_profile_data.get('last_donation_date') if donor_profile_data else None,
                )
                DonorApplication.objects.create(
                    user=user,
                    application_role=AccountProfile.Role.DONOR,
                    full_name=profile.full_name,
                    formatted_name=profile.full_name,
                    sex=profile.sex or 'Male',
                    date_born=parsed_bday.isoformat() if parsed_bday else '',
                    last_donated=(donor_profile_data.get('last_donation_date').isoformat()
                                  if donor_profile_data and donor_profile_data.get('last_donation_date') else ''),
                    email=user.email,
                    phone_number=profile.phone_number,
                    blood_type=resolved_blood_type,
                    barangay=profile.barangay,
                )
            # Clear verification session keys to prevent reuse
            request.session.pop('signup_verified', None)
            request.session.pop('signup_verified_email', None)
            request.session.pop('signup_email', None)
            request.session.pop('signup_username', None)
            request.session.pop('signup_password', None)
            request.session.pop('signup_draft', None)
    except IntegrityError:
        # A concurrent signup can win between the checks above and the insert.
        # Identify which unique field actually collided instead of always
        # telling the user their email is already registered.
        if User.objects.filter(email__iexact=email).exists():
            return JsonResponse(
                {
                    'error': {
                        'code': 'email_exists',
                        'message': 'This email is already registered. Log in to that account, then choose Register As to apply for the other role.',
                    }
                },
                status=409,
            )
        if User.objects.filter(username__iexact=final_username).exists():
            return JsonResponse(
                {'error': {'code': 'username_exists', 'message': 'This username is already taken. Please choose another one.'}},
                status=409,
            )
        return JsonResponse(
            {'error': {'code': 'registration_conflict', 'message': 'The account could not be created because one of its details conflicts with an existing record. Please review the form and try again.'}},
            status=409,
        )

    response_user = {
        'user_id': user.pk,
        'full_name': profile.full_name,
        'email': user.email,
        'phone_number': profile.phone_number,
        'barangay': profile.barangay,
        'role': profile.role,
        'account_status': profile.account_status,
        'created_at': timezone.localtime(profile.created_at).isoformat(),
    }
    if profile.role == AccountProfile.Role.REQUESTER:
        requester = user.requester_profile
        response_user['requester_profile'] = {
            'requester_type': requester.requester_type,
            'relationship_to_patient': requester.relationship_to_patient,
        }
    else:
        donor = user.donor_profile
        response_user['donor_profile'] = {
            'blood_type': donor.blood_type.code,
            'availability_status': donor.availability_status,
            'eligibility_status': donor.eligibility_status,
            'last_donation_date': donor.last_donation_date.isoformat() if donor.last_donation_date else None,
        }

    return JsonResponse({
        'message': 'Registration successful.',
        'user': response_user,
        # Let the new user sign in explicitly. Login will route pending
        # registrations to the pending-verification screen.
        'redirect_url': f"{reverse('login')}?registered=1",
    }, status=201)


def lookups(request):
    if request.method != 'GET':
        return JsonResponse(
            {'error': {'code': 'method_not_allowed', 'message': 'Use GET for lookup data.'}},
            status=405,
        )
    return JsonResponse({
        'blood_types': list(BloodType.objects.values('id', 'code')),
        'barangays': list(Barangay.objects.values('id', 'name', 'city')),
    })
