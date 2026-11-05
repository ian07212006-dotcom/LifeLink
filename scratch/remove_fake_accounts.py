import sys, os
sys.path.insert(0, os.path.abspath('backend'))
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lifelink.settings')
import django
django.setup()

from django.contrib.auth import get_user_model
from accounts.models import (
    AccountProfile,
    DonorProfile,
    BloodRequest,
    HospitalPersonnel,
    DonorApplication,
)

User = get_user_model()

# 1. Identify fake users (all created with @example.com during admin seeding)
fake_emails = [
    'juancho.inactive@example.com',
    'clarissa.rojas@example.com',
    'juancho.active@example.com',
    'choleng@example.com',
    'paciano@example.com',
]

print("=== REMOVING FAKE ACCOUNTS ===")
fake_users = User.objects.filter(email__in=fake_emails) | User.objects.filter(username__in=fake_emails)
for u in fake_users:
    username = u.username
    email = u.email
    # Delete related BloodRequests
    br_req = BloodRequest.objects.filter(requester=u).delete()
    br_don = BloodRequest.objects.filter(donor=u).delete()
    # Delete donor profile and account profile
    dp = DonorProfile.objects.filter(user=u).delete()
    ap = AccountProfile.objects.filter(user=u).delete()
    # Delete user
    u.delete()
    print(f"Deleted fake user: {username} ({email})")

# 2. Remove test hospital personnel created by test scripts
test_personnel = HospitalPersonnel.objects.filter(personnel_name='Nurse Test Santos')
count_hp = test_personnel.count()
test_personnel.delete()
print(f"Deleted {count_hp} test hospital personnel records ('Nurse Test Santos').")

# 3. Remove fake donor applications with dummy @example.com
dummy_apps = DonorApplication.objects.filter(email__in=['juancho.tech@example.com', 'maria.santos@example.com'])
count_apps = dummy_apps.count()
dummy_apps.delete()
print(f"Deleted {count_apps} dummy donor applications ('Juancho Tech', 'Maria Santos').")

print("\n=== REMAINING USERS IN DATABASE ===")
for u in User.objects.all():
    profile = getattr(u, 'account_profile', None)
    role = profile.role if profile else 'none'
    status = profile.account_status if profile else 'N/A'
    name = profile.full_name if profile else ''
    print(f"ID: {u.id} | User: {u.username} | Name: {name} | Role: {role} | Status: {status}")

print("\n=== REMAINING INACTIVE ACCOUNTS IN ADMIN ===")
for p in AccountProfile.objects.filter(account_status='inactive'):
    print(f"Profile ID: {p.id} | Name: {p.full_name} | User: {p.user.username}")

print("\n=== REMAINING ADMIN RECORDS (Blood Requests) ===")
for r in BloodRequest.objects.all():
    req_name = r.requester.account_profile.full_name if (r.requester and hasattr(r.requester, 'account_profile')) else (r.requester.username if r.requester else 'None')
    don_name = r.donor.account_profile.full_name if (r.donor and hasattr(r.donor, 'account_profile')) else (r.donor.username if r.donor else 'None')
    print(f"Request ID: {r.id} | Requester: {req_name} | Donor: {don_name} | Status: {r.status}")

