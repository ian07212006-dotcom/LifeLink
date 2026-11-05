import os
import sys
import django

sys.path.append(os.path.abspath('backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lifelink.settings')
django.setup()

from django.test import Client
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from accounts.models import AccountProfile, DonorApplication, HospitalPersonnel, BloodRequest

def run_tests():
    print("--- 1. Testing Admin Authentication Credentials ---")
    user = authenticate(username='admin', password='admin123')
    assert user is not None, "FAILED: admin with admin123 authentication failed!"
    print("SUCCESS: admin / admin123 authenticated successfully.")

    wrong_user = authenticate(username='admin', password='wrongpassword')
    assert wrong_user is None, "FAILED: incorrect password was accepted!"
    print("SUCCESS: Incorrect password properly rejected.")

    client = Client()

    print("\n--- 2. Testing Route Protection ---")
    # Anonymous request
    resp = client.get('/admin-portal/')
    assert resp.status_code == 302 and '/admin-portal/login/' in resp.url, f"FAILED: anonymous access not redirected, got {resp.status_code}"
    print(f"SUCCESS: Anonymous user redirected to {resp.url}")

    # Regular donor access attempt
    donor_user = User.objects.filter(account_profile__role='donor').first()
    if donor_user:
        client.force_login(donor_user)
        resp = client.get('/admin-portal/')
        assert resp.status_code == 302 and '/admin-portal/login/' in resp.url, f"FAILED: donor user was not blocked, got {resp.status_code}"
        print(f"SUCCESS: Regular donor user blocked from admin dashboard and redirected to {resp.url}")
        client.logout()

    print("\n--- 3. Testing Admin Dashboard Access ---")
    client.force_login(user)
    resp = client.get('/admin-portal/')
    assert resp.status_code == 200, f"FAILED: admin dashboard returned {resp.status_code}"
    assert b"Good Morning," in resp.content and b"Admin!" in resp.content
    print("SUCCESS: Admin dashboard loaded with 200 OK and greeting.")

    # Test all 4 tabs
    for tab in ['applications', 'personnel', 'inactive', 'records']:
        resp = client.get(f'/admin-portal/?tab={tab}')
        assert resp.status_code == 200, f"FAILED: tab {tab} returned {resp.status_code}"
        print(f"SUCCESS: Tab '{tab}' rendered with 200 OK.")

    print("\n--- 4. Testing Admin Operations ---")
    # Register Personnel POST
    resp = client.post('/admin-portal/', {
        'action': 'register_personnel',
        'hospital_name': 'Philippine Heart Center',
        'personnel_name': 'Nurse Test Santos',
        'staff_role': 'Blood Drive Lead',
        'phone_number': '0917-999-0000',
    })
    assert resp.status_code == 302
    created_hp = HospitalPersonnel.objects.filter(personnel_name='Nurse Test Santos').first()
    assert created_hp is not None, "FAILED: Hospital personnel was not created in DB!"
    print(f"SUCCESS: Registered hospital personnel: {created_hp.personnel_name}")

    # Approve Donor Application POST
    pending_app = DonorApplication.objects.filter(status='pending').first()
    if pending_app:
        app_id = pending_app.id
        resp = client.post('/admin-portal/', {
            'action': 'approve_application',
            'application_id': app_id,
        })
        assert resp.status_code == 302
        pending_app.refresh_from_db()
        assert pending_app.status == 'approved', "FAILED: Donor application status not updated to approved!"
        print(f"SUCCESS: Approved donor application for {pending_app.full_name}")

    # Test JSON details endpoints
    if pending_app:
        resp = client.get(f'/admin-portal/api/applications/{pending_app.id}/')
        assert resp.status_code == 200
        data = resp.json()
        assert data['full_name'] == pending_app.full_name
        print(f"SUCCESS: Application JSON endpoint returned {data['full_name']}")

    rec = BloodRequest.objects.first()
    if rec:
        resp = client.get(f'/admin-portal/api/records/{rec.id}/')
        assert resp.status_code == 200
        data = resp.json()
        assert data['hospital_name'] == rec.hospital_name
        print(f"SUCCESS: Record JSON endpoint returned {data['hospital_name']}")

    print("\n--- 5. Testing Regression on Existing Portals ---")
    client.logout()
    # Test regular login page
    resp = client.get('/login/')
    assert resp.status_code == 200, f"FAILED: /login/ returned {resp.status_code}"
    print("SUCCESS: Regular /login/ works with 200 OK.")

    # Test home page
    resp = client.get('/home/')
    assert resp.status_code == 200, f"FAILED: /home/ returned {resp.status_code}"
    print("SUCCESS: Regular /home/ works with 200 OK.")

    # Test landing page
    resp = client.get('/landing/')
    assert resp.status_code == 200, f"FAILED: /landing/ returned {resp.status_code}"
    print("SUCCESS: Regular /landing/ works with 200 OK.")

    # Test donor dashboard with logged-in donor
    if donor_user:
        client.force_login(donor_user)
        resp = client.get('/donor/')
        assert resp.status_code == 200, f"FAILED: /donor/ returned {resp.status_code}"
        print("SUCCESS: Donor portal /donor/ remains functional with 200 OK.")

    print("\n===========================================")
    print("ALL TESTS PASSED WITH 100% SUCCESS!")
    print("===========================================")

if __name__ == '__main__':
    run_tests()

