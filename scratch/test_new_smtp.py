import sys, os
sys.path.insert(0, os.path.abspath('backend'))
sys.path.insert(0, os.path.abspath('.'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lifelink.settings')
import django
django.setup()

from django.conf import settings
from django.core.mail import send_mail, EmailMessage
from django.test import Client
from django.contrib.auth import authenticate, get_user_model
from accounts.models import PasswordResetCode

print("=" * 60)
print("TEST 1: Inspect Django Email Settings")
print("=" * 60)
print("DEFAULT_FROM_EMAIL:", settings.DEFAULT_FROM_EMAIL)
options = settings.MAILERS['default']['OPTIONS']
print("SMTP Host:", options.get('host'))
print("SMTP Port:", options.get('port'))
print("SMTP TLS:", options.get('use_tls'))
print("SMTP User:", options.get('username'))

assert settings.DEFAULT_FROM_EMAIL == 'LifeLink <lifelink2110@gmail.com>', f"Wrong DEFAULT_FROM_EMAIL: {settings.DEFAULT_FROM_EMAIL}"
assert options.get('username') == 'lifelink2110@gmail.com', f"Wrong username: {options.get('username')}"
print("PASS: Settings correctly configured for LifeLink <lifelink2110@gmail.com>.")

print("\n" + "=" * 60)
print("TEST 2: Real SMTP Authentication & Outgoing Email Send")
print("=" * 60)
recipient = 'cuasitojahred0610@gmail.com'
msg = EmailMessage(
    subject="LifeLink System Test - New Sender Verification",
    body="This is an automated test verifying the LifeLink <lifelink2110@gmail.com> sender identity.",
    from_email=settings.DEFAULT_FROM_EMAIL,
    to=[recipient],
)
print(f"Sending email from: '{msg.from_email}' to '{recipient}'...")
sent_count = msg.send(fail_silently=False)
assert sent_count == 1, f"Expected 1 sent email, got {sent_count}"
print(f"PASS: Email sent successfully via Gmail SMTP (sent={sent_count}) with sender display: '{msg.from_email}'!")

print("\n" + "=" * 60)
print("TEST 3: End-to-End Forgot Password with New Sender")
print("=" * 60)
client = Client()
# Clean previous cooldown for donor test account
PasswordResetCode.objects.filter(email=recipient).delete()

print(f"Requesting 6-digit code via /api/send-reset-code/ for {recipient}...")
resp = client.post('/api/send-reset-code/', data={'email': recipient})
assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.content}"
resp_json = resp.json()
print("Response:", resp_json)
assert resp_json.get('success') is True, f"Failed: {resp_json}"

# Check DB code record
latest_code = PasswordResetCode.objects.filter(email=recipient, is_used=False).first()
assert latest_code is not None, "PasswordResetCode record was not created!"
print(f"PASS: 6-digit verification code created and emailed! (Record ID: {latest_code.id}, attempts: {latest_code.attempts})")

print("\n" + "=" * 60)
print("ALL SMTP TESTS PASSED SUCCESSFULLY!")
print("=" * 60)

