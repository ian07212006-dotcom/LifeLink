import os
import sys
from datetime import timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + '/..'))
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + '/../..'))

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from accounts.models import (
    AccountProfile,
    BloodType,
    PasswordResetCode,
    SignupVerificationCode,
)


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class EmailOTPWorkflowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.User = get_user_model()
        self.blood_type, _ = BloodType.objects.get_or_create(code='O+')
        mail.outbox.clear()

    def test_01_smtp_settings_configuration(self):
        """1. Verify Gmail SMTP settings match exact requirements."""
        self.assertEqual(settings.EMAIL_HOST, 'smtp.gmail.com')
        self.assertEqual(settings.EMAIL_PORT, 587)
        self.assertTrue(settings.EMAIL_USE_TLS)
        self.assertFalse(settings.EMAIL_USE_SSL)
        self.assertEqual(settings.EMAIL_HOST_USER, 'lifelink2110@gmail.com')
        self.assertTrue(len(settings.EMAIL_HOST_PASSWORD) >= 16)
        self.assertEqual(settings.DEFAULT_FROM_EMAIL, 'LifeLink <lifelink2110@gmail.com>')
        print("PASS: SMTP Settings Configuration verified.")

    @patch('secrets.randbelow', return_value=1234)
    def test_02_signup_workflow_full(self, mock_rand):
        """2. Full test of Signup Email Verification workflow."""
        test_email = 'test.signup.user@example.com'

        # Step A: Submit signup form
        signup_data = {
            'first_name': 'Juan',
            'surname': 'Dela Cruz',
            'middle_initial': 'M',
            'birthdate': '1995-05-15',
            'sex': 'Male',
            'barangay': 'Batasan Hills',
            'phone': '09171234567',
            'blood_type': str(self.blood_type.id),
            'email': test_email,
            'role': 'donor',
            'terms': 'on',
            'privacy': 'on',
        }
        resp = self.client.post('/signup/', signup_data, follow=True)
        self.assertEqual(resp.status_code, 200)

        # Check email sent in outbox
        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.subject, 'LifeLink – Email Verification Code')
        self.assertEqual(sent_email.from_email, 'LifeLink <lifelink2110@gmail.com>')
        self.assertEqual(sent_email.to, [test_email])
        self.assertIn('5 minutes', sent_email.body)
        self.assertIn('do not share', sent_email.body.lower())
        self.assertIn('LifeLink', sent_email.body)

        # Check that OTP was created (1234 + 1000 = 2234)
        expected_code = str(1234 + 1000)
        code_entry = SignupVerificationCode.objects.filter(email=test_email, is_used=False).first()
        self.assertIsNotNone(code_entry, "Signup verification code was not generated")
        self.assertEqual(code_entry.attempts, 0)
        self.assertTrue(check_password(expected_code, code_entry.code_hash))

        # Expiration must be approximately 5 minutes (within 300s +/- 5s)
        lifetime = (code_entry.expires_at - code_entry.created_at).total_seconds()
        self.assertAlmostEqual(lifetime, 300, delta=5, msg="OTP lifetime must be exactly 5 minutes")

        # Session must have draft and email
        session = self.client.session
        self.assertEqual(session.get('signup_email'), test_email)
        self.assertFalse(session.get('signup_verified'))

        # Step B: Test cooldown on Resend Code
        resend_resp = self.client.post('/api/resend-signup-code/', content_type='application/json')
        self.assertEqual(resend_resp.status_code, 429, "Resend before 60s cooldown must return 429")
        self.assertIn('cooldown', resend_resp.json())

        # Step C: Test wrong OTP submission
        wrong_resp = self.client.post('/verify-email/', {'code': '0000'})
        self.assertContains(wrong_resp, 'Invalid verification code')
        code_entry.refresh_from_db()
        self.assertEqual(code_entry.attempts, 1)

        # Step D: Test brute-force limit (5 attempts)
        for i in range(4):
            self.client.post('/verify-email/', {'code': '0000'})
        code_entry.refresh_from_db()
        self.assertTrue(code_entry.is_used, "Code must be invalidated after 5 failed attempts")

        # Step E: Resend Code after bypassing cooldown (simulate elapsed time)
        code_entry.created_at = timezone.now() - timedelta(seconds=65)
        code_entry.save(update_fields=['created_at'])

        mail.outbox.clear()
        resend_ok = self.client.post('/api/resend-signup-code/', content_type='application/json')
        self.assertEqual(resend_ok.status_code, 200)
        self.assertTrue(resend_ok.json().get('success'))
        self.assertEqual(len(mail.outbox), 1)

        new_entry = SignupVerificationCode.objects.filter(email=test_email, is_used=False).order_by('-created_at').first()
        self.assertIsNotNone(new_entry)
        self.assertNotEqual(new_entry.id, code_entry.id)

        # Step F: Test expired OTP
        new_entry.expires_at = timezone.now() - timedelta(seconds=10)
        new_entry.save(update_fields=['expires_at'])

        expired_resp = self.client.post('/verify-email/', {'code': expected_code})
        self.assertContains(expired_resp, 'expired')
        new_entry.refresh_from_db()
        self.assertTrue(new_entry.is_used)

        # Step G: Generate fresh active code and verify successfully
        code_entry.created_at = timezone.now() - timedelta(seconds=65)
        code_entry.save(update_fields=['created_at'])
        new_entry.created_at = timezone.now() - timedelta(seconds=65)
        new_entry.save(update_fields=['created_at'])

        self.client.post('/api/resend-signup-code/', content_type='application/json')
        active_entry = SignupVerificationCode.objects.filter(email=test_email, is_used=False).order_by('-created_at').first()

        verify_resp = self.client.post('/verify-email/', {'code': expected_code})
        self.assertEqual(verify_resp.status_code, 302)
        self.assertIn('/password/', verify_resp.url)

        active_entry.refresh_from_db()
        self.assertTrue(active_entry.is_used, "Verified OTP must be marked as used")
        self.assertTrue(self.client.session.get('signup_verified'))

        # Step H: Security test on Registration endpoint
        # Test 1: Mismatched email rejected
        spoof_reg = self.client.post('/api/register/', {
            'full_name': 'Attacker User',
            'email': 'hacker@example.com',
            'phone_number': '09123456789',
            'barangay': 'Cubao',
            'role': 'donor',
            'blood_type_id': str(self.blood_type.id),
            'password': 'Password123!',
        }, content_type='application/json')
        self.assertEqual(spoof_reg.status_code, 403, "Registering different email from verified session must be 403")

        # Test 2: Matching email succeeds
        valid_reg = self.client.post('/api/register/', {
            'full_name': 'Juan Dela Cruz',
            'email': test_email,
            'phone_number': '09171234567',
            'barangay': 'Batasan Hills',
            'role': 'donor',
            'blood_type_id': str(self.blood_type.id),
            'password': 'SecurePassword123!',
        }, content_type='application/json')
        self.assertEqual(valid_reg.status_code, 201)

        # Check DB user and profile
        created_user = self.User.objects.filter(email=test_email).first()
        self.assertIsNotNone(created_user)
        self.assertEqual(created_user.account_profile.role, 'donor')
        self.assertEqual(created_user.donor_profile.blood_type.code, 'O+')

        # Test 3: OTP / session cannot be reused to register another account
        reuse_reg = self.client.post('/api/register/', {
            'full_name': 'Juan Duplicate',
            'email': test_email,
            'phone_number': '09171234567',
            'barangay': 'Batasan Hills',
            'role': 'donor',
            'blood_type_id': str(self.blood_type.id),
            'password': 'SecurePassword123!',
        }, content_type='application/json')
        self.assertEqual(reuse_reg.status_code, 403, "Session cannot be reused for duplicate registration")
        print("PASS: Signup Email Verification full workflow verified.")

    @patch('secrets.randbelow', return_value=1234)
    def test_03_change_password_workflow_full(self, mock_rand):
        """3. Full test of Change Password Email OTP workflow."""
        test_email = 'existing.donor@example.com'
        initial_password = 'InitialPassword123!'
        new_password = 'BrandNewPassword456!'
        expected_code = str(1234 + 1000)

        # Create existing user
        user = self.User.objects.create_user(
            username=test_email,
            email=test_email,
            password=initial_password,
        )
        AccountProfile.objects.create(
            user=user,
            full_name='Maria Santos',
            phone_number='09189876543',
            role=AccountProfile.Role.DONOR,
        )

        # Step A: Request OTP for non-existent account -> generic success, no code in DB
        ghost_resp = self.client.post('/api/send-reset-code/', {'email': 'ghost@example.com'})
        self.assertEqual(ghost_resp.status_code, 200)
        self.assertTrue(ghost_resp.json().get('success'))
        self.assertFalse(PasswordResetCode.objects.filter(email='ghost@example.com').exists())

        # Step B: Request OTP for existing account
        mail.outbox.clear()
        send_resp = self.client.post('/api/send-reset-code/', {'email': test_email})
        self.assertEqual(send_resp.status_code, 200)
        self.assertTrue(send_resp.json().get('success'))

        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertEqual(sent_email.subject, 'LifeLink – Password Reset Verification Code')
        self.assertEqual(sent_email.from_email, 'LifeLink <lifelink2110@gmail.com>')
        self.assertEqual(sent_email.to, [test_email])
        self.assertIn('5 minutes', sent_email.body)
        self.assertIn('do not share', sent_email.body.lower())
        self.assertIn('LifeLink', sent_email.body)

        code_entry = PasswordResetCode.objects.filter(email=test_email, is_used=False).first()
        self.assertIsNotNone(code_entry, "PasswordResetCode was not generated")
        self.assertEqual(code_entry.attempts, 0)
        self.assertTrue(check_password(expected_code, code_entry.code_hash))

        # 5 minutes expiry check
        lifetime = (code_entry.expires_at - code_entry.created_at).total_seconds()
        self.assertAlmostEqual(lifetime, 300, delta=5, msg="OTP lifetime must be 5 minutes")

        # Step C: Test 60-second cooldown
        cooldown_resp = self.client.post('/api/send-reset-code/', {'email': test_email})
        self.assertEqual(cooldown_resp.status_code, 429)

        # Step D: Test wrong OTP submission
        wrong_resp = self.client.post('/change-password/', {
            'email': test_email,
            'new_password': new_password,
            'confirm_password': new_password,
            'code': '9999',
        })
        self.assertContains(wrong_resp, 'Invalid verification code')
        code_entry.refresh_from_db()
        self.assertEqual(code_entry.attempts, 1)

        # Step E: Test brute force limit (5 attempts)
        for i in range(4):
            self.client.post('/change-password/', {
                'email': test_email,
                'new_password': new_password,
                'confirm_password': new_password,
                'code': '9999',
            })
        code_entry.refresh_from_db()
        self.assertTrue(code_entry.is_used, "Code must be invalidated after 5 failed attempts")

        # Step F: Request new code after cooldown
        code_entry.created_at = timezone.now() - timedelta(seconds=65)
        code_entry.save(update_fields=['created_at'])

        self.client.post('/api/send-reset-code/', {'email': test_email})
        new_entry = PasswordResetCode.objects.filter(email=test_email, is_used=False).order_by('-created_at').first()
        self.assertIsNotNone(new_entry)
        self.assertNotEqual(new_entry.id, code_entry.id)

        # Step G: Test expired OTP
        new_entry.expires_at = timezone.now() - timedelta(seconds=10)
        new_entry.save(update_fields=['expires_at'])

        expired_resp = self.client.post('/change-password/', {
            'email': test_email,
            'new_password': new_password,
            'confirm_password': new_password,
            'code': expected_code,
        })
        self.assertContains(expired_resp, 'expired')

        # Step H: Generate active code, change password successfully
        new_entry.created_at = timezone.now() - timedelta(seconds=65)
        new_entry.save(update_fields=['created_at'])
        self.client.post('/api/send-reset-code/', {'email': test_email})

        active_entry = PasswordResetCode.objects.filter(email=test_email, is_used=False).order_by('-created_at').first()

        change_resp = self.client.post('/change-password/', {
            'email': test_email,
            'new_password': new_password,
            'confirm_password': new_password,
            'code': expected_code,
        })
        self.assertEqual(change_resp.status_code, 302)
        self.assertIn('/login/?reset=1', change_resp.url)

        # Verify old password no longer works
        self.assertIsNone(authenticate(username=test_email, password=initial_password))

        # Verify new password works
        authed_user = authenticate(username=test_email, password=new_password)
        self.assertIsNotNone(authed_user)
        self.assertEqual(authed_user.email, test_email)

        # Verify code is invalidated
        active_entry.refresh_from_db()
        self.assertTrue(active_entry.is_used)

        # Verify reusing code fails
        reuse_resp = self.client.post('/change-password/', {
            'email': test_email,
            'new_password': 'AnotherPassword789!',
            'confirm_password': 'AnotherPassword789!',
            'code': expected_code,
        })
        self.assertContains(reuse_resp, 'No active verification code found')
        print("PASS: Change Password Email OTP full workflow verified.")
