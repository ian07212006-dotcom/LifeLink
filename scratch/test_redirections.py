import os
import sys
import django

sys.path.append(os.path.abspath('backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lifelink.settings')
django.setup()

from django.test import Client
from django.contrib.auth.models import User
from accounts.models import AccountProfile

def test_flows():
    print("==========================================================")
    print("STARTING COMPREHENSIVE AUTHENTICATION & REDIRECTION TESTS")
    print("==========================================================")

    client = Client()

    # Get accounts
    admin_user = User.objects.filter(username='admin').first()
    assert admin_user is not None, "admin user does not exist! Run init_admin first."

    donor_user = User.objects.filter(username='juancho.active@example.com').first()
    assert donor_user is not None, "juancho.active donor user does not exist in DB!"

    requester_user = User.objects.filter(username='clarissa.rojas@example.com').first()
    assert requester_user is not None, "clarissa.rojas requester user does not exist in DB!"

    # -------------------------------------------------------------------------
    # TEST 1: Admin logs in at standard /login/
    # -------------------------------------------------------------------------
    print("\n[TEST 1] Admin logs in at standard /login/ page...")
    client.logout()
    resp = client.post('/login/', {
        'username': 'admin',
        'password': 'admin123',
    })
    assert resp.status_code == 302, f"Expected redirect (302), got {resp.status_code}"
    assert resp.url == '/admin-portal/', f"Admin was NOT redirected to /admin-portal/! Redirected to: {resp.url}"
    print(f" PASS: Admin was redirected directly to {resp.url} (NOT /home/)")

    # -------------------------------------------------------------------------
    # TEST 2: Admin visits /home/ directly while authenticated
    # -------------------------------------------------------------------------
    print("\n[TEST 2] Authenticated admin attempts to visit /home/ directly...")
    resp = client.get('/home/')
    assert resp.status_code == 302, f"Admin was able to load /home/! Got {resp.status_code}"
    assert resp.url == '/admin-portal/', f"Admin on /home/ was not redirected to /admin-portal/! Redirected to: {resp.url}"
    print(f" PASS: Admin navigating to /home/ was automatically intercepted and redirected to {resp.url}")

    # -------------------------------------------------------------------------
    # TEST 3: Admin visits root / (map_test) directly while authenticated
    # -------------------------------------------------------------------------
    print("\n[TEST 3] Authenticated admin attempts to visit root / directly...")
    resp = client.get('/')
    assert resp.status_code == 302, f"Admin was able to load /! Got {resp.status_code}"
    assert resp.url == '/admin-portal/', f"Admin on / was not redirected to /admin-portal/! Redirected to: {resp.url}"
    print(f" PASS: Admin navigating to / was automatically redirected to {resp.url}")

    # -------------------------------------------------------------------------
    # TEST 4: Admin visits /donor/ or /requester/ directly while authenticated
    # -------------------------------------------------------------------------
    print("\n[TEST 4] Authenticated admin attempts to visit /donor/ and /requester/...")
    resp_donor = client.get('/donor/')
    assert resp_donor.status_code == 302 and resp_donor.url == '/admin-portal/', f"Admin on /donor/ was not redirected! Got {resp_donor.status_code}"
    resp_req = client.get('/requester/')
    assert resp_req.status_code == 302 and resp_req.url == '/admin-portal/', f"Admin on /requester/ was not redirected! Got {resp_req.status_code}"
    print(" PASS: Admin cannot view Donor or Requester dashboards (automatically redirected to /admin-portal/)")

    # -------------------------------------------------------------------------
    # TEST 5: Admin logs in at dedicated /admin-portal/login/
    # -------------------------------------------------------------------------
    print("\n[TEST 5] Admin logs in at dedicated /admin-portal/login/...")
    client.logout()
    resp = client.post('/admin-portal/login/', {
        'username': 'admin',
        'password': 'admin123',
    })
    assert resp.status_code == 302 and resp.url == '/admin-portal/', f"Dedicated admin login did not redirect to dashboard! Got: {resp.url}"
    print(f" PASS: Admin login redirected to {resp.url}")

    # -------------------------------------------------------------------------
    # TEST 6: Admin Logout
    # -------------------------------------------------------------------------
    print("\n[TEST 6] Admin logs out...")
    resp = client.get('/admin-portal/logout/')
    assert resp.status_code == 302 and '/admin-portal/login/' in resp.url, f"Admin logout did not redirect to admin login! Got: {resp.url}"
    # Verify session is dead
    resp_after = client.get('/admin-portal/')
    assert resp_after.status_code == 302 and '/admin-portal/login/' in resp_after.url
    print(f" PASS: Admin logout terminated session and redirected to {resp.url}")

    # -------------------------------------------------------------------------
    # TEST 7: Donor logs in and accesses Home Page & Donor Portal
    # -------------------------------------------------------------------------
    print("\n[TEST 7] Donor logs in and accesses Home Page & Donor Portal...")
    client.logout()
    resp = client.post('/login/', {
        'username': donor_user.username,
        'password': 'password123',
    })
    assert resp.status_code == 302 and resp.url == '/home/', f"Donor was not redirected to /home/! Got {resp.url if hasattr(resp, 'url') else resp.status_code}"
    print(f" PASS: Donor redirected to {resp.url}")

    resp_home = client.get('/home/')
    assert resp_home.status_code == 200, f"Donor could not load /home/! Got {resp_home.status_code}"
    assert b"Request Blood" in resp_home.content and b"Donate Blood" in resp_home.content
    print(" PASS: Donor properly sees the Home Page with 'Request Blood' and 'Donate Blood'")

    resp_donor = client.get('/donor/')
    assert resp_donor.status_code == 200
    print(" PASS: Donor properly accesses /donor/ dashboard")

    # Donor trying to access Admin Dashboard
    resp_admin_hack = client.get('/admin-portal/')
    assert resp_admin_hack.status_code == 302 and '/admin-portal/login/' in resp_admin_hack.url
    print(" PASS: Donor is BLOCKED from accessing /admin-portal/ dashboard")

    # -------------------------------------------------------------------------
    # TEST 8: Requester logs in and accesses Home Page & Requester Portal
    # -------------------------------------------------------------------------
    print("\n[TEST 8] Requester logs in and accesses Home Page & Requester Portal...")
    client.logout()
    resp = client.post('/login/', {
        'username': requester_user.username,
        'password': 'password123',
    })
    assert resp.status_code == 302 and resp.url == '/home/', f"Requester was not redirected to /home/! Got {resp.url if hasattr(resp, 'url') else resp.status_code}"
    print(f" PASS: Requester redirected to {resp.url}")

    resp_home = client.get('/home/')
    assert resp_home.status_code == 200
    assert b"Request Blood" in resp_home.content and b"Donate Blood" in resp_home.content
    print(" PASS: Requester properly sees the Home Page")

    resp_req = client.get('/requester/')
    assert resp_req.status_code == 200
    print(" PASS: Requester properly accesses /requester/ dashboard")

    # Requester trying to access Admin Dashboard
    resp_admin_hack2 = client.get('/admin-portal/')
    assert resp_admin_hack2.status_code == 302 and '/admin-portal/login/' in resp_admin_hack2.url
    print(" PASS: Requester is BLOCKED from accessing /admin-portal/ dashboard")

    print("\n==========================================================")
    print("ALL REDIRECTION AND PORTAL SEPARATION TESTS PASSED 100%!")
    print("==========================================================")

if __name__ == '__main__':
    test_flows()
