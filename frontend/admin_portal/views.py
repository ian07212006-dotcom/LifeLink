import re
import base64
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from accounts.models import (
    AccountProfile,
    BloodType,
    Barangay,
    DonorProfile,
    DonorApplication,
    HospitalPersonnel,
    BloodRequest,
)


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

            # If linked to an AccountProfile, activate it
            if application.user and hasattr(application.user, 'account_profile'):
                application.user.account_profile.account_status = AccountProfile.Status.ACTIVE
                application.user.account_profile.save()
            if application.user and hasattr(application.user, 'donor_profile'):
                application.user.donor_profile.availability_status = DonorProfile.Availability.AVAILABLE
                application.user.donor_profile.save(update_fields=['availability_status'])

            messages.success(request, f'Donor application for "{application.full_name}" has been approved.')
            return redirect('/admin-portal/?tab=applications')

        elif action == 'reject_application':
            app_id = request.POST.get('application_id')
            application = get_object_or_404(DonorApplication, id=app_id)
            application.status = DonorApplication.ApplicationStatus.REJECTED
            application.save()
            if application.user and hasattr(application.user, 'donor_profile'):
                application.user.donor_profile.availability_status = DonorProfile.Availability.UNAVAILABLE
                application.user.donor_profile.save(update_fields=['availability_status'])
            messages.info(request, f'Donor application for "{application.full_name}" marked as rejected.')
            return redirect('/admin-portal/?tab=applications')

        elif action == 'reactivate_account':
            profile_id = request.POST.get('profile_id')
            profile = get_object_or_404(AccountProfile, id=profile_id)
            profile.account_status = AccountProfile.Status.ACTIVE
            profile.save()
            if hasattr(profile.user, 'donor_profile'):
                profile.user.donor_profile.availability_status = DonorProfile.Availability.AVAILABLE
                profile.user.donor_profile.save()
            messages.success(request, f'Account for "{profile.full_name}" has been reactivated.')
            return redirect('/admin-portal/?tab=inactive')

        elif action == 'deactivate_account':
            profile_id = request.POST.get('profile_id')
            profile = get_object_or_404(AccountProfile, id=profile_id)
            profile.account_status = AccountProfile.Status.INACTIVE
            profile.save()
            if hasattr(profile.user, 'donor_profile'):
                profile.user.donor_profile.availability_status = DonorProfile.Availability.UNAVAILABLE
                profile.user.donor_profile.save()
            messages.info(request, f'Account for "{profile.full_name}" is now inactive.')
            return redirect('/admin-portal/?tab=inactive')

    # Data queries
    pending_applications = DonorApplication.objects.filter(status=DonorApplication.ApplicationStatus.PENDING)
    approved_applications = DonorApplication.objects.filter(status=DonorApplication.ApplicationStatus.APPROVED)
    all_applications = DonorApplication.objects.all()

    inactive_accounts = AccountProfile.objects.filter(
        account_status=AccountProfile.Status.INACTIVE
    ).select_related('user')

    personnel_records = HospitalPersonnel.objects.all()

    admin_records = BloodRequest.objects.all().select_related(
        'requester', 'donor', 'blood_type',
        'requester__account_profile', 'donor__account_profile'
    )

    context = {
        'active_tab': active_tab,
        'pending_applications': pending_applications,
        'approved_applications': approved_applications,
        'all_applications': all_applications,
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
        'created_at': app.created_at.strftime('%B %d, %Y'),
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
        'donation_time': rec.donation_time.strftime('%B %d, %Y %I:%M %p'),
        'deadline': rec.deadline.strftime('%B %d, %Y'),
        'note': rec.note or 'No notes recorded.',
    })

