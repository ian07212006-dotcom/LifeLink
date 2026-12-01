import datetime
import json
import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import (
    AccountProfile,
    AppNotification,
    BloodType,
    Barangay,
    DonorProfile,
    DonorApplication,
    RequesterProfile,
)
from accounts.services import (
    check_donor_inactivity,
    reactivate_donor_account,
    record_donor_activity,
)


class DonorAccountStatusTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.blood_type_o, _ = BloodType.objects.get_or_create(code='O+')
        self.barangay, _ = Barangay.objects.get_or_create(name='Culiat', city='Quezon City')

        # Create an admin user
        self.admin_user = User.objects.create_superuser(
            username='admin_test',
            email='admin@lifelink.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=self.admin_user,
            full_name='Admin Test',
            phone_number='09170000000',
            role=AccountProfile.Role.ADMIN,
            account_status=AccountProfile.Status.ACTIVE,
        )

        # Create a donor user
        self.donor_user = User.objects.create_user(
            username='donor_test',
            email='donor@lifelink.org',
            password='Password123!',
        )
        self.donor_account = AccountProfile.objects.create(
            user=self.donor_user,
            full_name='Juan Dela Cruz',
            phone_number='09171234567',
            role=AccountProfile.Role.DONOR,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
            last_activity=timezone.now(),
        )
        self.donor_profile = DonorProfile.objects.create(
            user=self.donor_user,
            blood_type=self.blood_type_o,
            availability_status=DonorProfile.Availability.AVAILABLE,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
        )
        DonorApplication.objects.create(
            user=self.donor_user,
            full_name='Juan Dela Cruz',
            phone_number='09171234567',
            blood_type=self.blood_type_o,
            status=DonorApplication.ApplicationStatus.APPROVED,
        )

    def test_donor_availability_toggle(self):
        """Test toggling Online/Offline availability via AJAX endpoint."""
        self.client.login(username='donor_test', password='Password123!')
        
        # Toggle to Offline
        response = self.client.post(
            reverse('toggle_availability'),
            {'status': 'unavailable'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertFalse(data['is_online'])
        self.assertEqual(data['availability_status'], 'unavailable')
        self.assertIn('Offline', data['status_text'])

        self.donor_profile.refresh_from_db()
        self.assertEqual(self.donor_profile.availability_status, 'unavailable')
        self.assertFalse(self.donor_profile.is_online)

        # Toggle to Online
        response = self.client.post(
            reverse('toggle_availability'),
            {'status': 'available'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['is_online'])
        self.assertEqual(data['availability_status'], 'available')
        self.assertIn('Online', data['status_text'])

        self.donor_profile.refresh_from_db()
        self.assertTrue(self.donor_profile.is_online)

    def test_availability_toggle_only_appears_on_donor_pages(self):
        """Availability card appears on donor dashboard AND donor profile page, but NOT on requester pages."""
        RequesterProfile.objects.create(
            user=self.donor_user,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        DonorApplication.objects.create(
            user=self.donor_user,
            application_role=DonorApplication.ApplicationRole.REQUESTER,
            full_name='Juan Dela Cruz',
            phone_number='09171234567',
            status=DonorApplication.ApplicationStatus.APPROVED,
        )
        self.client.login(username='donor_test', password='Password123!')

        # Should NOT appear on requester dashboard
        requester_response = self.client.get(reverse('requester_dashboard'), follow=True)
        self.assertNotContains(requester_response, 'id="avail-card"')

        # MUST appear on donor dashboard
        donor_response = self.client.get(reverse('donor_dashboard'))
        self.assertContains(donor_response, 'id="avail-card"')

        # MUST also appear on donor profile page (availability is accessible from all donor pages)
        profile_response = self.client.get(reverse('donor_profile'))
        self.assertContains(profile_response, 'id="avail-card"')

    def test_requester_role_never_sees_availability_toggle(self):
        requester = User.objects.create_user(
            username='toggle_requester',
            email='toggle-requester@lifelink.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=requester,
            full_name='Toggle Requester',
            phone_number='09179999996',
            role=AccountProfile.Role.REQUESTER,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        RequesterProfile.objects.create(
            user=requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        self.client.login(username='toggle_requester', password='Password123!')

        requester_response = self.client.get(reverse('requester_dashboard'))
        self.assertNotContains(requester_response, 'id="avail-card"')

        # Requesters may open this dashboard route, but cannot manage donor availability.
        donor_response = self.client.get(reverse('donor_dashboard'), follow=True)
        self.assertNotContains(donor_response, 'id="avail-card"')

    def test_logout_and_login_preserve_saved_availability(self):
        for availability in (
            DonorProfile.Availability.AVAILABLE,
            DonorProfile.Availability.UNAVAILABLE,
        ):
            with self.subTest(availability=availability):
                self.donor_profile.availability_status = availability
                self.donor_profile.save(update_fields=['availability_status'])
                self.client.login(username='donor_test', password='Password123!')

                logout_response = self.client.get(reverse('logout'))
                self.assertEqual(logout_response.status_code, 302)
                self.donor_profile.refresh_from_db()
                self.assertEqual(self.donor_profile.availability_status, availability)

                login_response = self.client.post(
                    reverse('login'),
                    {'username': 'donor_test', 'password': 'Password123!'},
                )
                self.assertEqual(login_response.status_code, 302)
                self.donor_profile.refresh_from_db()
                self.assertEqual(self.donor_profile.availability_status, availability)
                self.client.get(reverse('logout'))

    def test_requester_cannot_change_donor_availability(self):
        requester = User.objects.create_user(
            username='availability_requester',
            email='availability-requester@lifelink.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=requester,
            full_name='Availability Requester',
            phone_number='09179999997',
            role=AccountProfile.Role.REQUESTER,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        self.client.login(username='availability_requester', password='Password123!')

        response = self.client.post(
            reverse('toggle_availability'),
            {'status': 'unavailable'},
        )

        self.assertEqual(response.status_code, 403)
        self.donor_profile.refresh_from_db()
        self.assertEqual(self.donor_profile.availability_status, DonorProfile.Availability.AVAILABLE)

    def test_7_day_inactivity_warning(self):
        """Donors inactive for 7 days receive warning email."""
        mail.outbox = []
        eight_days_ago = timezone.now() - datetime.timedelta(days=8)
        self.donor_account.last_activity = eight_days_ago
        self.donor_account.inactivity_email_sent = False
        self.donor_account.save()

        result = check_donor_inactivity()
        self.assertEqual(result['warned'], 1)
        self.assertEqual(result['inactivated'], 0)

        self.donor_account.refresh_from_db()
        self.assertTrue(self.donor_account.inactivity_email_sent)
        self.assertIsNotNone(self.donor_account.inactivity_email_sent_at)
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.ACTIVE)

        # Check that warning email was sent
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Inactivity Reminder', mail.outbox[0].subject)
        self.assertIn('3 days', mail.outbox[0].body)

    def test_10_day_inactivity_auto_deactivation(self):
        """A warning starts a three-day grace period before inactivation."""
        mail.outbox = []
        eleven_days_ago = timezone.now() - datetime.timedelta(days=11)
        self.donor_account.last_activity = eleven_days_ago
        self.donor_account.save()

        result = check_donor_inactivity()
        self.assertEqual(result['warned'], 1)
        self.assertEqual(result['inactivated'], 0)

        self.donor_account.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.ACTIVE)
        self.donor_account.inactivity_email_sent_at = timezone.now() - datetime.timedelta(days=3, seconds=1)
        self.donor_account.save(update_fields=['inactivity_email_sent_at'])

        result = check_donor_inactivity()
        self.assertEqual(result['inactivated'], 1)
        self.donor_account.refresh_from_db()
        self.donor_profile.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.INACTIVE)
        self.assertIsNotNone(self.donor_account.inactive_since)
        self.assertEqual(self.donor_profile.availability_status, DonorProfile.Availability.AVAILABLE)

        self.assertEqual(len(mail.outbox), 2)
        self.assertIn('Inactivity Reminder', mail.outbox[0].subject)
        self.assertIn('Now Inactive', mail.outbox[1].subject)
        self.assertIn('NOT been deleted', mail.outbox[1].body)
        self.assertTrue(self.donor_account.inactive_email_sent)

    def test_auto_reactivation_on_donor_login(self):
        """Inactive donor account automatically reactivates upon login."""
        self.donor_profile.availability_status = DonorProfile.Availability.UNAVAILABLE
        self.donor_profile.save(update_fields=['availability_status'])
        self.donor_account.account_status = AccountProfile.Status.INACTIVE
        self.donor_account.inactive_since = timezone.now()
        self.donor_account.inactivity_email_sent = True
        self.donor_account.save()

        mail.outbox = []
        response = self.client.post(
            reverse('login'),
            {'username': 'donor_test', 'password': 'Password123!'},
        )
        self.assertEqual(response.status_code, 302)

        self.donor_account.refresh_from_db()
        self.donor_profile.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.ACTIVE)
        self.assertIsNone(self.donor_account.inactive_since)
        self.assertFalse(self.donor_account.inactivity_email_sent)
        self.assertIsNotNone(self.donor_account.reactivated_at)
        self.assertFalse(self.donor_profile.is_online)

        # Reactivation email confirmation sent
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Welcome Back', mail.outbox[0].subject)

    def test_admin_donor_account_status_filters_and_actions(self):
        """Test Admin Portal Donor Account Status page, filter tabs, and manual actions."""
        self.client.login(username='admin_test', password='Password123!')

        # Access donor_status tab
        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=all')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Donor Account Status')
        self.assertContains(response, 'Juan Dela Cruz')
        self.assertContains(response, 'Available')
        self.assertContains(response, 'Offline')
        self.assertContains(response, 'Inactive')

        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=offline')
        self.assertNotContains(response, 'Juan Dela Cruz')
        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=available')
        self.assertContains(response, 'Juan Dela Cruz')

        # Switching donor to Offline reflects immediately in Admin filter
        self.donor_profile.availability_status = DonorProfile.Availability.UNAVAILABLE
        self.donor_profile.save(update_fields=['availability_status'])
        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=offline')
        self.assertContains(response, 'Juan Dela Cruz')
        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=available')
        self.assertNotContains(response, 'Juan Dela Cruz')

        # Switching donor back to Online reflects immediately
        self.donor_profile.availability_status = DonorProfile.Availability.AVAILABLE
        self.donor_profile.save(update_fields=['availability_status'])
        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=available')
        self.assertContains(response, 'Juan Dela Cruz')

        # Admin marks donor inactive
        post_resp = self.client.post(
            reverse('admin_dashboard'),
            {
                'action': 'deactivate_account',
                'profile_id': self.donor_account.id,
                'filter': 'all',
                'inactive_reason': AccountProfile.InactivationReason.NO_RESPONSE,
            },
        )
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(post_resp.url, '/admin-portal/?tab=donor_status&filter=inactive')
        self.donor_account.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.INACTIVE)
        self.assertEqual(self.donor_account.inactive_reason, AccountProfile.InactivationReason.NO_RESPONSE)
        self.assertEqual(self.donor_account.inactive_reason_other, '')
        inactive_resp = self.client.get(post_resp.url)
        self.assertContains(inactive_resp, 'adm-alert-toast')
        self.assertContains(inactive_resp, 'Inactivation Reason:')
        self.assertContains(inactive_resp, 'No response after reminder')

        # Admin reactivates donor
        post_resp = self.client.post(
            reverse('admin_dashboard'),
            {'action': 'reactivate_account', 'profile_id': self.donor_account.id, 'filter': 'all'},
        )
        self.assertEqual(post_resp.status_code, 302)
        self.donor_account.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.ACTIVE)
        self.assertEqual(self.donor_account.inactive_reason, '')
        self.assertEqual(self.donor_account.inactive_reason_other, '')

        # JSON details API
        json_resp = self.client.get(
            reverse('admin_api_donor_details', kwargs={'user_id': self.donor_user.id})
        )
        self.assertEqual(json_resp.status_code, 200)
        data = json_resp.json()
        self.assertEqual(data['full_name'], 'Juan Dela Cruz')
        self.assertEqual(data['blood_type'], 'O+')
        self.assertTrue(data['is_active'])

    def test_admin_inactivation_requires_reason_and_custom_other_detail(self):
        self.client.login(username='admin_test', password='Password123!')
        endpoint = reverse('admin_dashboard')

        missing_reason = self.client.post(endpoint, {
            'action': 'deactivate_account',
            'profile_id': self.donor_account.id,
            'filter': 'all',
        })
        self.assertEqual(missing_reason.status_code, 302)
        self.donor_account.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.ACTIVE)

        missing_custom_reason = self.client.post(endpoint, {
            'action': 'deactivate_account',
            'profile_id': self.donor_account.id,
            'filter': 'all',
            'inactive_reason': AccountProfile.InactivationReason.OTHER,
            'inactive_reason_other': '   ',
        })
        self.assertEqual(missing_custom_reason.status_code, 302)
        self.donor_account.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.ACTIVE)

        response = self.client.post(endpoint, {
            'action': 'deactivate_account',
            'profile_id': self.donor_account.id,
            'filter': 'available',
            'inactive_reason': AccountProfile.InactivationReason.OTHER,
            'inactive_reason_other': 'Repeated abusive messages to donors',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/admin-portal/?tab=donor_status&filter=inactive')
        self.donor_account.refresh_from_db()
        self.assertEqual(self.donor_account.account_status, AccountProfile.Status.INACTIVE)
        self.assertEqual(self.donor_account.inactive_reason, AccountProfile.InactivationReason.OTHER)
        self.assertEqual(self.donor_account.inactive_reason_other, 'Repeated abusive messages to donors')

        inactive_response = self.client.get(response.url)
        self.assertContains(inactive_response, 'Other: Repeated abusive messages to donors')

    def test_pending_application_blood_type_renders_in_admin_list(self):
        blood_type_a, _ = BloodType.objects.get_or_create(code='A+')
        DonorApplication.objects.create(
            full_name='Pending Donor Example',
            phone_number='09175551234',
            blood_type=blood_type_a,
        )
        self.client.login(username='admin_test', password='Password123!')

        response = self.client.get(reverse('admin_dashboard') + '?tab=applications')

        self.assertContains(response, 'Pending Donor Example')
        # New table layout: blood type is shown in the View modal (via JSON),
        # not in the table row itself. The row shows the applicant name and role.
        self.assertContains(response, 'ra-applicant-name')
        self.assertNotContains(response, '{{ app.blood_type.code')

    def test_katsu_and_new_donors_share_the_default_card_layout(self):
        katsu = User.objects.create_user(
            username='katsu',
            email='katsu@example.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=katsu,
            full_name='Katsu A. Pogi',
            phone_number='09175550000',
            role=AccountProfile.Role.DONOR,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        DonorProfile.objects.create(
            user=katsu,
            blood_type=self.blood_type_o,
            availability_status=DonorProfile.Availability.UNAVAILABLE,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
        )
        self.client.login(username='admin_test', password='Password123!')

        response = self.client.get(reverse('admin_dashboard') + '?tab=donor_status&filter=all')
        html = response.content.decode()
        cards = re.findall(
            r'<article class="adm-record-card donor-status-card"[^>]*>.*?</article>',
            html,
            re.DOTALL,
        )
        katsu_card = next(card for card in cards if f'data-donor-id="{katsu.id}"' in card)
        positions = [
            katsu_card.index('donor-status-name'),
            katsu_card.index('donor-status-blood'),
            katsu_card.index('donor-status-contact'),
            katsu_card.index('donor-badge-row'),
            katsu_card.index('donor-status-meta'),
            katsu_card.index('donor-status-actions'),
        ]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('katsu@example.org', katsu_card)
        for card in cards:
            card_positions = [
                card.index('donor-status-name'),
                card.index('donor-status-blood'),
                card.index('donor-status-contact'),
                card.index('donor-badge-row'),
                card.index('donor-status-meta'),
                card.index('donor-status-actions'),
            ]
            self.assertEqual(card_positions, sorted(card_positions))

    def test_activity_resets_the_warning_period(self):
        self.donor_account.last_activity = timezone.now() - datetime.timedelta(days=8)
        self.donor_account.inactivity_email_sent = True
        self.donor_account.inactivity_email_sent_at = timezone.now() - datetime.timedelta(days=1)
        self.donor_account.save()

        self.assertTrue(record_donor_activity(self.donor_user))

        self.donor_account.refresh_from_db()
        self.assertFalse(self.donor_account.inactivity_email_sent)
        self.assertIsNone(self.donor_account.inactivity_email_sent_at)
        self.assertLess(timezone.now() - self.donor_account.last_activity, datetime.timedelta(minutes=1))

    @patch('accounts.api_views.geocode_hospital', return_value=None)
    def test_inactive_selected_donor_is_not_sent_a_request(self, _geocode):
        requester = User.objects.create_user(
            username='requester_test',
            email='requester@lifelink.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=requester,
            full_name='Requester Test',
            phone_number='09179999999',
            role=AccountProfile.Role.REQUESTER,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        RequesterProfile.objects.create(
            user=requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        self.donor_account.account_status = AccountProfile.Status.INACTIVE
        self.donor_account.save(update_fields=['account_status'])
        self.client.login(username='requester_test', password='Password123!')

        response = self.client.post(
            reverse('api-create-request'),
            data=json.dumps({
                'blood_type': 'O+',
                'hospital_name': 'Test Hospital',
                'hospital_address': 'Quezon City',
                'relationship': 'Parent',
                'urgency': 'Urgent',
                'donation_time': '2026-12-01T10:00:00',
                'deadline': '2026-12-02',
                'communication_channels': ['09179999999'],
                'num_donors_needed': 1,
                'donor_ids': [self.donor_user.id],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['skipped'][0]['donor_id'], self.donor_user.id)
        self.assertEqual(self.donor_user.received_requests.count(), 0)

    def test_inactive_donor_is_not_returned_by_matching(self):
        requester = User.objects.create_user(
            username='matching_requester',
            email='matching-requester@lifelink.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=requester,
            full_name='Matching Requester',
            phone_number='09179999998',
            role=AccountProfile.Role.REQUESTER,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        RequesterProfile.objects.create(
            user=requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        self.client.login(username='matching_requester', password='Password123!')

        response = self.client.get(
            reverse('api-match-donors'),
            {'blood_type': 'O+'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual([d['id'] for d in response.json()['donors']], [self.donor_user.id])

        self.donor_account.account_status = AccountProfile.Status.INACTIVE
        self.donor_account.save(update_fields=['account_status'])
        response = self.client.get(
            reverse('api-match-donors'),
            {'blood_type': 'O+'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['donors'], [])

    def test_new_blood_request_creates_donor_bell_notification(self):
        requester = User.objects.create_user(
            username='notification_requester',
            email='notification-requester@lifelink.org',
            password='Password123!',
        )
        AccountProfile.objects.create(
            user=requester,
            full_name='Notification Requester',
            phone_number='09179999997',
            role=AccountProfile.Role.REQUESTER,
            account_status=AccountProfile.Status.ACTIVE,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        RequesterProfile.objects.create(
            user=requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        self.client.login(username='notification_requester', password='Password123!')
        donation_time = (timezone.now() + datetime.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%S')
        deadline = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()

        with patch('accounts.api_views.geocode_hospital', return_value=None), patch(
            'accounts.api_views.send_sms'
        ):
            response = self.client.post(
                reverse('api-create-request'),
                data=json.dumps({
                    'blood_type': 'O+',
                    'hospital_name': 'Test Hospital',
                    'hospital_address': 'Quezon City',
                    'relationship': 'Self',
                    'urgency': 'Urgent',
                    'donation_time': donation_time,
                    'deadline': deadline,
                    'communication_channels': ['09179999997'],
                    'num_donors_needed': 1,
                    'donor_ids': [self.donor_user.id],
                }),
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 201, response.content)
        notification = AppNotification.objects.get(user=self.donor_user)
        self.assertEqual(notification.kind, AppNotification.Kind.REQUEST)
        self.assertIn('O+ blood donation request', notification.message)
        self.assertEqual(notification.blood_request_id, response.json()['request_ids'][0])
