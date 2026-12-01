from django.test import TestCase, Client
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.hashers import make_password
from accounts.models import PasswordResetCode

class AuthUIRefreshTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_login_page_ui(self):
        response = self.client.get('/login/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # LifeLink logo
        self.assertIn('LifeLink-Logo.png', content)
        # Welcome Back title & subtitle
        self.assertIn('Welcome Back', content)
        self.assertIn('Sign in to continue to LifeLink.', content)
        # Labels without colons
        self.assertIn('Username or Email', content)
        self.assertNotIn('Username:', content)
        self.assertNotIn('Password:', content)
        # Placeholders
        self.assertIn('placeholder="Enter your username or email"', content)
        self.assertIn('placeholder="Enter your password"', content)
        # Checkbox and forgot link
        self.assertIn('Remember me', content)
        self.assertIn('Forgot password?', content)
        # Button and footer link
        self.assertIn('Log In', content)
        self.assertIn("Don't have an account?", content)
        self.assertIn('Create an account', content)
        self.assertIn('/signup/', content)

    def test_signup_page_ui(self):
        response = self.client.get('/signup/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # LifeLink logo
        self.assertIn('LifeLink-Logo.png', content)
        # Create an Account title & subtitle
        self.assertIn('Create an Account', content)
        self.assertIn('Join LifeLink and get started.', content)
        # Labels without colons
        self.assertIn('>Username<', content)
        self.assertIn('>Email<', content)
        self.assertIn('>Password<', content)
        self.assertIn('>Confirm Password<', content)
        self.assertNotIn('Username:', content)
        self.assertNotIn('Email:', content)
        self.assertNotIn('Set a Password:', content)
        # Merged Terms & Privacy checkbox
        self.assertIn('terms_privacy', content)
        self.assertIn('Terms &amp; Conditions', content)
        self.assertIn('Privacy Policy', content)
        # Button & footer link
        self.assertIn('Create Account', content)
        self.assertIn('Already have an account?', content)
        self.assertIn('Sign In', content)
        self.assertIn('/login/', content)

    def test_change_password_page_ui(self):
        response = self.client.get('/change-password/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # LifeLink logo
        self.assertIn('LifeLink-Logo.png', content)
        # Change Password title & subtitle
        self.assertIn('Change Password', content)
        self.assertIn('Reset your password to regain access to your account.', content)
        # Labels without colons
        self.assertIn('>Email<', content)
        self.assertIn('>Verification Code<', content)
        self.assertIn('>New Password<', content)
        self.assertIn('>Confirm Password<', content)
        self.assertNotIn('Email:', content)
        self.assertNotIn('4 Digits Code', content)
        self.assertNotIn('4 Digits Code:', content)
        self.assertNotIn('New Password:', content)
        self.assertNotIn('Confirm Password:', content)
        # Placeholders
        self.assertIn('placeholder="Enter your registered email"', content)
        self.assertIn('placeholder="Create a new password"', content)
        self.assertIn('placeholder="Re-enter your new password"', content)
        self.assertIn('placeholder="Enter the 4-digit verification code"', content)
        # Send Code button
        self.assertIn('Send Code', content)
        # Helper text
        self.assertIn("We'll send a verification code to your email.", content)
        # Update Password button
        self.assertIn('Update Password', content)
        # Password requirements display element
        self.assertIn('id="pwd-requirements"', content)
        self.assertIn('Must be at least 8 characters long', content)
        # Footer link
        self.assertIn('Remember your password?', content)
        self.assertIn('/login/', content)

    def test_validate_reset_code_api(self):
        # Create a test reset code
        email = "testreset@example.com"
        code = "4829"
        PasswordResetCode.objects.create(
            email=email,
            code_hash=make_password(code),
            expires_at=timezone.now() + timedelta(minutes=5)
        )

        # Valid code
        res = self.client.post('/api/validate-reset-code/', {'email': email, 'code': code})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json().get('success'))

        # Invalid code
        res_bad = self.client.post('/api/validate-reset-code/', {'email': email, 'code': '9999'})
        self.assertEqual(res_bad.status_code, 400)
        self.assertFalse(res_bad.json().get('success'))

    def test_send_reset_code_email_existence(self):
        # Non-existent email must return 404
        res = self.client.post('/api/send-reset-code/', {'email': 'nonexistent@example.com'})
        self.assertEqual(res.status_code, 404)
        data = res.json()
        self.assertFalse(data.get('success'))
        self.assertEqual(data.get('error'), 'No account was found with this email address.')

        # Registered user of ANY role (e.g. Personnel or Admin) can request reset code
        from django.contrib.auth import get_user_model
        from accounts.models import AccountProfile
        User = get_user_model()
        hp_user, _ = User.objects.get_or_create(username='hp_test', email='hp_test@hospital.com')
        AccountProfile.objects.get_or_create(user=hp_user, role=AccountProfile.Role.HOSPITAL_PERSONNEL, full_name='Dr. Test')

        res_hp = self.client.post('/api/send-reset-code/', {'email': 'hp_test@hospital.com'})
        self.assertEqual(res_hp.status_code, 200)
        self.assertTrue(res_hp.json().get('success'))
        self.assertEqual(res_hp.json().get('cooldown'), 60)

    def test_code_input_padding(self):
        response = self.client.get('/change-password/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('padding: 0 10px !important;', content)

    def test_signup_validation_ui(self):
        response = self.client.get('/signup/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        # Banner removed
        self.assertNotIn('id="form-error"', content)
        self.assertNotIn('class="error error-banner"', content)

        # Username warning message directly below username field
        self.assertIn('id="username-warning-msg"', content)
        self.assertIn('This username is already taken.', content)
        pos_user = content.find('id="id_username"')
        pos_user_msg = content.find('id="username-warning-msg"')
        pos_email = content.find('id="id_email"')
        self.assertTrue(pos_user < pos_user_msg < pos_email)

        # Email warning message directly below email field
        self.assertIn('id="email-warning-msg"', content)
        self.assertIn('Please enter a valid email address.', content)
        pos_email_msg = content.find('id="email-warning-msg"')
        pos_pass = content.find('id="id_password"')
        self.assertTrue(pos_email < pos_email_msg < pos_pass)

        # Password mismatch warning message directly below confirm password field
        self.assertIn('id="password-match-warning-msg"', content)
        self.assertIn('Passwords do not match.', content)
        pos_confirm = content.find('id="id_confirm_password"')
        pos_match_msg = content.find('id="password-match-warning-msg"')
        pos_terms_msg = content.find('id="terms-warning-msg"')
        self.assertTrue(pos_confirm < pos_match_msg < pos_terms_msg)

        # Terms validation message directly above checkbox and below Confirm Password
        self.assertIn('id="terms-warning-msg"', content)
        self.assertIn('Please accept the Terms &amp; Conditions and Privacy Policy.', content)
        self.assertIn('⚠', content)
        self.assertNotIn('before creating your account', content)
        # Position check: terms-warning-msg appears before consent-group
        pos_check = content.find('id="id_terms_privacy"')
        self.assertTrue(pos_terms_msg < pos_check)

    def test_login_validation_ui(self):
        response = self.client.get('/login/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        # Auth warning element exists
        self.assertIn('id="auth-msg"', content)
        self.assertIn('⚠', content)
        # Position check: auth-msg is below Password field and above options
        pos_pass = content.find('id="login-password"')
        pos_msg = content.find('id="auth-msg"')
        pos_opts = content.find('class="options"')
        self.assertTrue(pos_pass < pos_msg < pos_opts, f"Expected pos_pass ({pos_pass}) < pos_msg ({pos_msg}) < pos_opts ({pos_opts})")

        # Post invalid credentials
        post_resp = self.client.post('/login/', {'username': 'nonexistent', 'password': 'wrongpassword'})
        self.assertEqual(post_resp.status_code, 200)
        post_content = post_resp.content.decode('utf-8')
        self.assertIn('Invalid username or password.', post_content)
        # Both inputs highlighted in red on failed credentials
        self.assertIn('id="login-username" class="box is-invalid"', post_content)
        self.assertIn('id="login-password" class="box is-invalid"', post_content)

    def test_signup_taken_username_and_email(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        User.objects.create_user(username='existing_user', email='existing@lifelink.com', password='Password123!')

        # 1. Test check availability API
        res_avail = self.client.get('/api/check-availability/?username=existing_user&email=existing@lifelink.com')
        self.assertEqual(res_avail.status_code, 200)
        data = res_avail.json()
        self.assertTrue(data.get('username_taken'))
        self.assertTrue(data.get('email_registered'))

        res_free = self.client.get('/api/check-availability/?username=free_user&email=free@lifelink.com')
        self.assertEqual(res_free.status_code, 200)
        data_free = res_free.json()
        self.assertFalse(data_free.get('username_taken'))
        self.assertFalse(data_free.get('email_registered'))

        # 2. Test server POST with registered email
        res_email = self.client.post('/signup/', {
            'username': 'newuser123',
            'email': 'existing@lifelink.com',
            'password': 'Password123!',
            'confirm_password': 'Password123!',
            'terms_privacy': 'on',
        })
        self.assertEqual(res_email.status_code, 200)
        c_email = res_email.content.decode('utf-8')
        self.assertIn('This email address is already registered.', c_email)
        self.assertIn('id="id_email" name="email" value="existing@lifelink.com"', c_email)
        self.assertIn('box form-input is-invalid', c_email)

        # 3. Test server POST with taken username
        res_user = self.client.post('/signup/', {
            'username': 'existing_user',
            'email': 'newunique@lifelink.com',
            'password': 'Password123!',
            'confirm_password': 'Password123!',
            'terms_privacy': 'on',
        })
        self.assertEqual(res_user.status_code, 200)
        c_user = res_user.content.decode('utf-8')
        self.assertIn('This username is already taken.', c_user)
        self.assertIn('id="id_username" name="username" value="existing_user"', c_user)
        self.assertIn('box form-input is-invalid', c_user)

    def test_no_baranggay_misspelling(self):
        import os
        matches = []
        target_str = 'bar' + 'ang' + 'gay'
        for root, dirs, files in os.walk('.'):
            if any(p in root for p in ['.git', '__pycache__', '.gemini', 'node_modules']):
                continue
            for f in files:
                if f.endswith(('.html', '.js', '.py', '.css')) and f != 'test_ui_revamp.py':
                    filepath = os.path.join(root, f)
                    with open(filepath, 'r', encoding='utf-8', errors='ignore') as fp:
                        content = fp.read()
                        if target_str in content.lower():
                            matches.append(filepath)
        self.assertEqual(matches, [], f"Found 'Baranggay' misspelling in: {matches}")
