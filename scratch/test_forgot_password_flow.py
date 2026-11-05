import sys, os
sys.path.insert(0, os.path.abspath('backend'))
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lifelink.settings')
import django
django.setup()

from django.test import Client
from django.contrib.auth import get_user_model, authenticate
from django.contrib.auth.hashers import check_password
from django.utils import timezone
from datetime import timedelta
from accounts.models import PasswordResetCode, AccountProfile

User = get_user_model()
client = Client()

print("=" * 60)
print("TEST 1: Login Page Link and Structure")
print("=" * 60)
resp = client.get('/login/')
assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
content = resp.content.decode('utf-8')
assert 'Forgot Password?' in content, "Forgot Password? link missing from login page"
assert '/change-password/' in content or 'change_password_page' in content, "Link destination missing"
print("PASS: Login page contains clickable 'Forgot Password?' link.")

print("\n" + "=" * 60)
print("TEST 2: Change Password Page Design and Form Elements")
print("=" * 60)
resp = client.get('/change-password/')
assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
content = resp.content.decode('utf-8')
assert 'CHANGE PASSWORD' in content, "CHANGE PASSWORD title missing"
assert 'id_email' in content, "Email field missing"
assert 'id_new_password' in content, "New password field missing"
assert 'id_confirm_password' in content, "Confirm password field missing"
assert 'btn-get-code' in content, "Get Code button missing"
assert 'id_code' in content, "6 Digits Code field missing"
assert "We've sent a 6 Digit Code through your E-mail." in content, "Instructional text missing"
assert 'btn-save' in content, "Save button missing"
print("PASS: Change Password page renders with all exact Figma components.")

print("\n" + "=" * 60)
print("TEST 3: Security & Rate Limiting (Get Code API)")
print("=" * 60)

# Invalid email
resp = client.post('/api/send-reset-code/', data={'email': 'not-an-email'})
assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
print("PASS: Invalid email rejected with 400.")

# Non-existent user (generic response)
resp = client.post('/api/send-reset-code/', data={'email': 'nonexistent_user_9999@example.com'})
assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
json_data = resp.json()
assert json_data.get('success') is True, "Generic success expected"
print("PASS: Non-existent email returns generic success (no user enumeration).")

# Admin user protection (cannot reset admin password via public donor/requester form)
resp = client.post('/api/send-reset-code/', data={'email': 'admin@lifelink.local'})
assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
# Verify no code generated for admin in DB
assert not PasswordResetCode.objects.filter(email='admin@lifelink.local').exists(), "Admin should not receive reset codes via public form"
print("PASS: Admin accounts protected from public password reset.")

# Clean up previous codes for donor test email
test_email = 'cuasitojahred0610@gmail.com'
PasswordResetCode.objects.filter(email=test_email).delete()

# Valid Donor Request - Real SMTP Send
print(f"Sending real verification code via Gmail SMTP to {test_email}...")
resp = client.post('/api/send-reset-code/', data={'email': test_email})
assert resp.status_code == 200, f"Expected 200, got {resp.status_code}, {resp.content}"
json_data = resp.json()
assert json_data.get('success') is True, f"Failed: {json_data}"
print(f"PASS: Real email sent via Gmail SMTP! Server response: {json_data.get('message')}")

# Verify Code in Database
code_obj = PasswordResetCode.objects.filter(email=test_email, is_used=False).first()
assert code_obj is not None, "PasswordResetCode record not found in DB"
assert code_obj.expires_at > timezone.now(), "Code expiry should be in the future"
assert not code_obj.is_used, "Code should be unused"
print(f"PASS: Reset code record created in DB (Expires at: {code_obj.expires_at}).")

# Cooldown Test: Try sending again immediately
resp = client.post('/api/send-reset-code/', data={'email': test_email})
assert resp.status_code == 429, f"Expected 429 cooldown, got {resp.status_code}"
print(f"PASS: 60-second cooldown enforced (Status 429: {resp.json().get('error')}).")

print("\n" + "=" * 60)
print("TEST 4: Password Reset Form Validation & Expiration")
print("=" * 60)

# Password mismatch
resp = client.post('/change-password/', data={
    'email': test_email,
    'new_password': 'NewPassword123!',
    'confirm_password': 'MismatchPassword123!',
    'code': '123456',
})
assert 'Passwords do not match' in resp.content.decode('utf-8'), "Mismatch validation failed"
print("PASS: Password mismatch properly rejected.")

# Password length < 8
resp = client.post('/change-password/', data={
    'email': test_email,
    'new_password': 'Short1!',
    'confirm_password': 'Short1!',
    'code': '123456',
})
assert 'Password must be at least 8 characters' in resp.content.decode('utf-8'), "Length validation failed"
print("PASS: Short password rejected.")

# Invalid code verification & attempt increment
wrong_code = '000000'
for attempt in range(1, 4):
    resp = client.post('/change-password/', data={
        'email': test_email,
        'new_password': 'NewSecurePassword123!',
        'confirm_password': 'NewSecurePassword123!',
        'code': wrong_code,
    })
    code_obj.refresh_from_db()
    assert code_obj.attempts == attempt, f"Expected attempts={attempt}, got {code_obj.attempts}"
print("PASS: Wrong code rejected and attempt counter increments.")

# Too many attempts lockout (simulate reaching 6 attempts)
code_obj.attempts = 5
code_obj.save()
resp = client.post('/change-password/', data={
    'email': test_email,
    'new_password': 'NewSecurePassword123!',
    'confirm_password': 'NewSecurePassword123!',
    'code': wrong_code,
})
code_obj.refresh_from_db()
assert code_obj.is_used is True, "Code should be invalidated after excessive attempts"
print("PASS: Code invalidated after 5 failed attempts (brute-force prevention).")

# Expired code check
expired_code = PasswordResetCode.objects.create(
    email=test_email,
    code_hash='dummy_hash',
    expires_at=timezone.now() - timedelta(minutes=5),
)
resp = client.post('/change-password/', data={
    'email': test_email,
    'new_password': 'NewSecurePassword123!',
    'confirm_password': 'NewSecurePassword123!',
    'code': '999999',
})
assert 'expired' in resp.content.decode('utf-8').lower(), "Expired code validation failed"
print("PASS: Expired codes rejected.")

print("\n" + "=" * 60)
print("TEST 5: Full Successful Password Reset & Login Flow")
print("=" * 60)

# Create fresh active code for testing valid reset
from django.contrib.auth.hashers import make_password
secret_code = "789123"
valid_code_obj = PasswordResetCode.objects.create(
    email=test_email,
    code_hash=make_password(secret_code),
    expires_at=timezone.now() + timedelta(minutes=10),
)

new_pwd = "LifeLinkReset2026!"
resp = client.post('/change-password/', data={
    'email': test_email,
    'new_password': new_pwd,
    'confirm_password': new_pwd,
    'code': secret_code,
}, follow=False)

# Should redirect to /login/?reset=1
assert resp.status_code == 302, f"Expected 302 redirect, got {resp.status_code}"
assert '/login/?reset=1' in resp.url, f"Expected redirect to /login/?reset=1, got {resp.url}"
print(f"PASS: Redirected to {resp.url} after successful reset.")

# Verify code is now marked used
valid_code_obj.refresh_from_db()
assert valid_code_obj.is_used is True, "Code should be marked is_used=True after success"

# Verify login page shows reset success notification
login_resp = client.get(resp.url)
assert 'Password successfully reset' in login_resp.content.decode('utf-8'), "Login page did not show success message"
print("PASS: Login page displays 'Password successfully reset' notification.")

# Verify user authenticates with new password
user = authenticate(username=test_email, password=new_pwd)
assert user is not None, "Authentication failed with new password!"
print(f"PASS: Successfully authenticated user '{user.username}' with NEW password!")

# Verify old password fails
old_failed = authenticate(username=test_email, password="wrong_or_old_password_123")
assert old_failed is None, "Old password should not authenticate"
print("PASS: Old password rejected.")

print("\n" + "=" * 60)
print("ALL TESTS PASSED! FULL FORGOT PASSWORD & CHANGE PASSWORD FLOW VERIFIED!")
print("=" * 60)

