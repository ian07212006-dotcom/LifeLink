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
        self.assertIn('/register-as/', verify_resp.url)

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
            'birthdate': '2000-01-01',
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

        # Step A: Request OTP for non-existent account -> 404 error, no email sent, no code in DB
        ghost_resp = self.client.post('/api/send-reset-code/', {'email': 'ghost@example.com'})
        self.assertEqual(ghost_resp.status_code, 404)
        self.assertFalse(ghost_resp.json().get('success'))
        self.assertEqual(ghost_resp.json().get('error'), 'No account was found with this email address.')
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

    @patch('secrets.randbelow', return_value=5678)
    def test_04_revised_registration_flow_donor(self, mock_rand):
        """4. Test the revised registration flow for Donor: Create Account -> OTP -> Register As -> Donor Form."""
        test_email = 'newdonor@example.com'
        test_username = 'newdonoruser'
        test_password = 'SecurePassword123!'
        expected_code = str(5678 + 1000)

        # Step 1: Create Account (Username, Email, Password, Confirm Password)
        signup_resp = self.client.post('/signup/', {
            'username': test_username,
            'email': test_email,
            'password': test_password,
            'confirm_password': test_password,
            'terms': 'on',
            'privacy': 'on',
        }, follow=False)
        self.assertEqual(signup_resp.status_code, 302)
        self.assertIn('/verify-email/', signup_resp.url)

        # Step 2: Email Verification
        verify_resp = self.client.post('/verify-email/', {'code': expected_code}, follow=False)
        self.assertEqual(verify_resp.status_code, 302)
        self.assertIn('/register-as/', verify_resp.url)

        # Step 3: Register As page accessible
        reg_as_resp = self.client.get('/register-as/')
        self.assertEqual(reg_as_resp.status_code, 200)
        self.assertContains(reg_as_resp, 'REGISTER AS:')
        self.assertContains(reg_as_resp, 'Donor')
        self.assertContains(reg_as_resp, 'Requester')

        # Step 4: Donor Form page accessible
        donor_form_resp = self.client.get('/register/donor/')
        self.assertEqual(donor_form_resp.status_code, 200)
        self.assertContains(donor_form_resp, 'Registering as:')
        self.assertContains(donor_form_resp, 'Donor')
        self.assertContains(donor_form_resp, 'First Name:')
        self.assertContains(donor_form_resp, 'Surname:')

        # Step 5: Submit Donor personal information form
        reg_post_resp = self.client.post('/register/donor/', {
            'first_name': 'Ana',
            'surname': 'Reyes',
            'middle_initial': 'C',
            'sex': 'Female',
            'barangay': 'Batasan Hills',
            'blood_type': str(self.blood_type.id),
            'birthdate': '1998-04-20',
            'phone': '09179998877',
        }, follow=False)
        self.assertEqual(reg_post_resp.status_code, 302)
        self.assertIn('/login/?registered=1', reg_post_resp.url)

        # Step 6: Verify User, AccountProfile, DonorProfile created with matching data
        donor_user = self.User.objects.filter(username=test_username).first()
        self.assertIsNotNone(donor_user)
        self.assertEqual(donor_user.email, test_email)
        self.assertEqual(donor_user.account_profile.role, 'donor')
        self.assertEqual(donor_user.account_profile.first_name, 'Ana')
        self.assertEqual(donor_user.account_profile.surname, 'Reyes')
        self.assertEqual(donor_user.account_profile.middle_initial, 'C')
        self.assertEqual(donor_user.account_profile.sex, 'Female')
        self.assertEqual(donor_user.account_profile.barangay, 'Batasan Hills')
        self.assertEqual(donor_user.donor_profile.blood_type.code, 'O+')

        # Step 7: Verify login with username and password
        auth_by_username = authenticate(username=test_username, password=test_password)
        self.assertIsNotNone(auth_by_username)

        # Step 8: Verify login with email and password via login_page
        login_resp = self.client.post('/login/', {
            'username': test_email,
            'password': test_password,
        }, follow=False)
        self.assertEqual(login_resp.status_code, 302)
        print("PASS: Revised Donor Registration Flow verified.")

    @patch('secrets.randbelow', return_value=8765)
    def test_05_revised_registration_flow_requester(self, mock_rand):
        """5. Test the revised registration flow for Requester: Create Account -> OTP -> Register As -> Requester Form."""
        test_email = 'newrequester@example.com'
        test_username = 'newrequesteruser'
        test_password = 'SecurePassword456!'
        expected_code = str(8765 + 1000)

        # Step 1: Create Account
        signup_resp = self.client.post('/signup/', {
            'username': test_username,
            'email': test_email,
            'password': test_password,
            'confirm_password': test_password,
            'terms': 'on',
            'privacy': 'on',
        }, follow=False)
        self.assertEqual(signup_resp.status_code, 302)

        # Step 2: Email Verification
        verify_resp = self.client.post('/verify-email/', {'code': expected_code}, follow=False)
        self.assertEqual(verify_resp.status_code, 302)
        self.assertIn('/register-as/', verify_resp.url)

        # Step 3: Requester Form page
        req_form_resp = self.client.get('/register/requester/')
        self.assertEqual(req_form_resp.status_code, 200)
        self.assertContains(req_form_resp, 'Requester')

        # Step 4: Submit personal info via /api/register/
        api_reg_resp = self.client.post('/api/register/', {
            'first_name': 'Marco',
            'surname': 'Santos',
            'middle_initial': 'P',
            'sex': 'Male',
            'barangay': 'Batasan Hills',
            'birthdate': '1992-11-10',
            'phone': '09181112233',
            'role': 'requester',
            'blood_type_id': str(self.blood_type.id),
        }, content_type='application/json')
        self.assertEqual(api_reg_resp.status_code, 201)

        # Step 5: Verify User, AccountProfile, RequesterProfile created
        req_user = self.User.objects.filter(username=test_username).first()
        self.assertIsNotNone(req_user)
        self.assertEqual(req_user.email, test_email)
        self.assertEqual(req_user.account_profile.role, 'requester')
        self.assertEqual(req_user.account_profile.first_name, 'Marco')
        self.assertEqual(req_user.account_profile.surname, 'Santos')
        self.assertEqual(req_user.requester_profile.requester_type, 'patient')

        print("PASS: Revised Requester Registration Flow verified.")

    def test_middle_initial_is_optional_for_donor_and_requester(self):
        for role in ('donor', 'requester'):
            email = f'optional-mi-{role}@example.com'
            username = f'optional-mi-{role}'
            session = self.client.session
            session.update({
                'signup_verified': True,
                'signup_email': email,
                'signup_username': username,
                'signup_password': 'SecurePassword456!',
            })
            session.save()

            form_response = self.client.get(f'/register/{role}/')
            self.assertContains(form_response, 'M.I:')
            self.assertNotContains(form_response, 'M.I. (Optional):')

            response = self.client.post(f'/register/{role}/', {
                'first_name': 'Alex',
                'surname': 'Sample',
                'sex': 'Male',
                'barangay': 'Batasan Hills',
                'blood_type': str(self.blood_type.id),
                'birthdate': '1998-04-20',
                'phone': '09179998877',
            })

            self.assertEqual(response.status_code, 302)
            profile = AccountProfile.objects.get(user__email=email)
            self.assertEqual(profile.middle_initial, '')
            self.assertEqual(profile.full_name, 'Alex Sample')
