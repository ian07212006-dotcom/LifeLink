from datetime import timedelta

from django.core import mail
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from accounts.models import (
    AccountProfile,
    BloodRequest,
    BloodType,
    DonorProfile,
    HospitalPersonnel,
    RequesterProfile,
)


class DonorRescheduleTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.requester = user_model.objects.create_user(username='requester')
        self.donor = user_model.objects.create_user(username='donor')
        self.blood_type, _ = BloodType.objects.get_or_create(code='A+')
        AccountProfile.objects.create(
            user=self.requester,
            full_name='Test Requester',
            phone_number='09123456789',
            role=AccountProfile.Role.REQUESTER,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        RequesterProfile.objects.create(
            user=self.requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        AccountProfile.objects.create(
            user=self.donor,
            full_name='Test Donor',
            phone_number='09987654321',
            role=AccountProfile.Role.DONOR,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        DonorProfile.objects.create(
            user=self.donor,
            blood_type=self.blood_type,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
        )
        self.original_time = timezone.now() + timedelta(days=2)
        self.blood_request = BloodRequest.objects.create(
            requester=self.requester,
            donor=self.donor,
            hospital_name='City Hospital',
            hospital_address='Quezon City',
            relationship='Parent',
            blood_type=self.blood_type,
            urgency='Not Urgent',
            donation_time=self.original_time,
            deadline=timezone.localdate() + timedelta(days=5),
            note='Requester instructions',
            communication_channels=[],
        )

    def submit_reschedule(self, additional_note=''):
        self.client.force_login(self.donor)
        return self.client.post('/donor/', {
            'action': 'reschedule',
            'request_id': self.blood_request.pk,
            'resched_date': '2030-05-12',
            'resched_time': '14:30',
            'resched_reason': 'I have a work conflict.',
            'resched_note': additional_note,
        })

    def test_requester_sees_saved_reschedule_without_changing_original_schedule(self):
        self.submit_reschedule('Please confirm the new time.')

        self.blood_request.refresh_from_db()
        self.assertEqual(self.blood_request.donation_time, self.original_time)
        self.assertEqual(self.blood_request.note, 'Requester instructions')
        self.assertEqual(self.blood_request.reschedule_reason, 'I have a work conflict.')
        self.assertEqual(self.blood_request.reschedule_note, 'Please confirm the new time.')

        self.client.force_login(self.requester)
        response = self.client.get('/requester/')

        self.assertContains(response, 'Proposed Date &amp; Time')
        self.assertContains(response, 'May 12, 2030')
        self.assertContains(response, '02:30 PM')
        self.assertContains(response, 'Reschedule Reason')
        self.assertContains(response, 'I have a work conflict.')
        self.assertContains(response, 'Additional Note')
        self.assertContains(response, 'Please confirm the new time.')
        self.assertNotContains(response, 'Requester instructions')

    def test_blank_additional_note_is_not_rendered_and_wrong_donor_cannot_reschedule(self):
        other_donor = get_user_model().objects.create_user(username='other-donor')
        self.client.force_login(other_donor)
        self.client.post('/donor/', {
            'action': 'reschedule',
            'request_id': self.blood_request.pk,
            'resched_date': '2030-05-12',
            'resched_time': '14:30',
            'resched_reason': 'Not authorized.',
        })
        self.blood_request.refresh_from_db()
        self.assertIsNone(self.blood_request.reschedule_date_time)

        self.submit_reschedule()
        self.client.force_login(self.requester)
        response = self.client.get('/requester/')

        self.assertContains(response, 'Reschedule Reason')
        self.assertNotContains(
            response,
            '<strong class="rqm-reschedule-label">Additional Note</strong>',
        )

    def test_reschedule_ui_elements_in_requester_dashboard(self):
        # Case 1: Without reschedule request
        self.client.force_login(self.requester)
        response_before = self.client.get('/requester/')
        self.assertContains(response_before, 'See Details')
        self.assertNotContains(response_before, 'View Request')
        self.assertNotContains(response_before, 'Pending Reschedule')
        self.assertNotContains(response_before, 'Reschedule Accepted')
        self.assertNotContains(response_before, 'Reschedule Rejected')

        # Case 2: With pending reschedule request
        self.submit_reschedule('Need to move to afternoon.')
        self.client.force_login(self.requester)
        response_after = self.client.get('/requester/')
        self.assertContains(response_after, 'Pending Reschedule')
        self.assertContains(response_after, 'View Request')
        self.assertContains(response_after, 'See Details')
        self.assertContains(response_after, f'resched-modal-{self.blood_request.pk}')
        self.assertContains(response_after, 'Test Donor')
        self.assertContains(response_after, 'Original Confirmed Schedule')
        self.assertContains(response_after, 'Proposed Date &amp; Time')
        self.assertContains(response_after, 'Reason for Rescheduling')
        self.assertContains(response_after, 'I have a work conflict.')
        self.assertContains(response_after, 'value="accept_reschedule"')
        self.assertContains(response_after, 'value="reject_reschedule"')

    def test_requester_accepts_reschedule(self):
        self.donor.email = 'donor@example.com'
        self.donor.save()
        self.submit_reschedule('Confirming schedule.')
        mail.outbox.clear()

        self.client.force_login(self.requester)
        post_response = self.client.post('/requester/', {
            'action': 'accept_reschedule',
            'request_id': self.blood_request.pk,
        }, follow=True)
        self.assertContains(post_response, 'Reschedule accepted')

        self.blood_request.refresh_from_db()
        self.assertEqual(self.blood_request.reschedule_status, BloodRequest.RescheduleStatus.ACCEPTED)
        self.assertEqual(self.blood_request.donation_time.year, 2030)
        self.assertEqual(self.blood_request.donation_time.month, 5)
        self.assertEqual(self.blood_request.donation_time.day, 12)
        local_donation_time = timezone.localtime(self.blood_request.donation_time)
        self.assertEqual(local_donation_time.hour, 14)
        self.assertEqual(local_donation_time.minute, 30)

        # Verify email was sent to donor
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('donor@example.com', mail.outbox[0].to)
        self.assertIn('Your reschedule request was accepted', mail.outbox[0].subject)

        # Verify badge on dashboard
        get_response = self.client.get('/requester/')
        self.assertContains(get_response, 'Reschedule Accepted')

    def test_requester_rejects_reschedule(self):
        self.donor.email = 'donor@example.com'
        self.donor.save()
        self.submit_reschedule('Confirming schedule.')
        mail.outbox.clear()

        self.client.force_login(self.requester)
        post_response = self.client.post('/requester/', {
            'action': 'reject_reschedule',
            'request_id': self.blood_request.pk,
        }, follow=True)
        self.assertContains(post_response, 'Reschedule rejected')

        self.blood_request.refresh_from_db()
        self.assertEqual(self.blood_request.reschedule_status, BloodRequest.RescheduleStatus.REJECTED)
        self.assertEqual(self.blood_request.donation_time, self.original_time)

        # Verify email was sent to donor
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('donor@example.com', mail.outbox[0].to)
        self.assertIn('Your reschedule request was rejected', mail.outbox[0].subject)

        # Verify badge on dashboard
        get_response = self.client.get('/requester/')
        self.assertContains(get_response, 'Reschedule Rejected')


class HospitalPersonnelDonationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff_user = user_model.objects.create_user(username='staff_test', password='password123')
        self.personnel = HospitalPersonnel.objects.create(
            user=self.staff_user,
            hospital_name='St. Luke Medical Center',
            personnel_name='Nurse Joy',
            staff_role='Chief Blood Bank Officer',
        )
        AccountProfile.objects.create(
            user=self.staff_user,
            full_name='Nurse Joy',
            phone_number='09112233445',
            role=AccountProfile.Role.DONOR,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )

        self.requester = user_model.objects.create_user(username='req_user')
        self.donor = user_model.objects.create_user(username='donor_user')
        AccountProfile.objects.create(user=self.requester, full_name='Req Person', phone_number='09111111111', registration_status=AccountProfile.RegistrationStatus.APPROVED)
        AccountProfile.objects.create(user=self.donor, full_name='Donor Person', phone_number='09222222222', registration_status=AccountProfile.RegistrationStatus.APPROVED)
        self.blood_type, _ = BloodType.objects.get_or_create(code='O+')
        RequesterProfile.objects.create(
            user=self.requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        DonorProfile.objects.create(
            user=self.donor,
            blood_type=self.blood_type,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
        )

        self.blood_request = BloodRequest.objects.create(
            requester=self.requester,
            donor=self.donor,
            hospital_name='St. Luke Medical Center',
            hospital_address='Quezon City',
            relationship='Self',
            blood_type=self.blood_type,
            urgency='High',
            donation_time=timezone.now() + timedelta(days=1),
            deadline=timezone.localdate() + timedelta(days=3),
            status=BloodRequest.RequestStatus.ACCEPTED,
        )

    def test_hospital_personnel_fail_donation_with_dropdown_reason(self):
        self.client.force_login(self.staff_user)
        selected_reason = "Failed Medical Screening"

        response = self.client.post('/hospital-portal/', {
            'action': 'failed',
            'request_id': self.blood_request.id,
            'reason': selected_reason,
        })
        self.assertRedirects(response, '/hospital-portal/')

        self.blood_request.refresh_from_db()
        self.assertEqual(self.blood_request.status, BloodRequest.RequestStatus.FAILED)
        self.assertEqual(self.blood_request.failure_reason, selected_reason)

        # In Failed tab, the saved reason is displayed in the modal
        get_response = self.client.get('/hospital-portal/?tab=failed')
        self.assertContains(get_response, selected_reason)
        self.assertContains(get_response, 'Reason (if Failed):')

    def test_hospital_personnel_fail_requires_reason(self):
        self.client.force_login(self.staff_user)
        response = self.client.post('/hospital-portal/', {
            'action': 'failed',
            'request_id': self.blood_request.id,
            'reason': '',
        })
        self.blood_request.refresh_from_db()
        self.assertEqual(self.blood_request.status, BloodRequest.RequestStatus.ACCEPTED)


class RequesterHistoryPageTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.requester = user_model.objects.create_user(
            username='history_requester',
            email='requester@example.test',
            password='password123',
        )
        AccountProfile.objects.create(
            user=self.requester,
            full_name='History Requester',
            phone_number='09123456789',
            role=AccountProfile.Role.REQUESTER,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        RequesterProfile.objects.create(
            user=self.requester,
            requester_type=RequesterProfile.RequesterType.PATIENT,
        )
        self.donor = user_model.objects.create_user(
            username='history_donor',
            email='donor@example.test',
            password='password123',
        )
        AccountProfile.objects.create(
            user=self.donor,
            full_name='History Donor',
            phone_number='09987654321',
            role=AccountProfile.Role.DONOR,
            registration_status=AccountProfile.RegistrationStatus.APPROVED,
        )
        self.blood_type, _ = BloodType.objects.get_or_create(code='A+')
        DonorProfile.objects.create(
            user=self.donor,
            blood_type=self.blood_type,
            eligibility_status=DonorProfile.Eligibility.ELIGIBLE,
        )
        self.client.force_login(self.requester)

    def create_request(self, status, **overrides):
        fields = {
            'requester': self.requester,
            'donor': self.donor,
            'hospital_name': 'Quezon City Medical Center',
            'hospital_address': 'Quezon City',
            'relationship': 'Mother',
            'blood_type': self.blood_type,
            'urgency': 'Urgent',
            'donation_time': timezone.now() + timedelta(days=2),
            'deadline': timezone.localdate() + timedelta(days=5),
            'num_donors_needed': 2,
            'note': 'Needed for a scheduled procedure.',
            'status': status,
        }
        fields.update(overrides)
        return BloodRequest.objects.create(**fields)

    def test_history_lists_finalized_records_and_preserves_them(self):
        completed = self.create_request(BloodRequest.RequestStatus.COMPLETED)
        failed = self.create_request(
            BloodRequest.RequestStatus.FAILED,
            failure_reason='Failed Medical Screening',
        )
        expired = self.create_request(BloodRequest.RequestStatus.EXPIRED)
        pending = self.create_request(BloodRequest.RequestStatus.PENDING)
        accepted = self.create_request(BloodRequest.RequestStatus.ACCEPTED)
        declined = self.create_request(BloodRequest.RequestStatus.DECLINED)

        response = self.client.get('/requester/?view=history')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'History of Records')
        self.assertContains(response, f'TXN-{completed.pk:04d}')
        self.assertContains(response, f'TXN-{failed.pk:04d}')
        self.assertContains(response, f'TXN-{expired.pk:04d}')
        self.assertContains(response, 'History Donor')
        self.assertContains(response, 'rqm-modal-history')
        self.assertContains(response, 'Transaction ID:', count=3)
        self.assertContains(response, 'Donors Needed:', count=3)
        self.assertContains(response, '@history_donor')
        self.assertContains(response, 'donor@example.test')
        self.assertContains(response, 'A+')
        self.assertContains(response, 'Quezon City Medical Center')
        self.assertContains(response, 'Needed for a scheduled procedure.')
        self.assertContains(response, 'Failed Medical Screening')
        self.assertNotContains(response, f'TXN-{pending.pk:04d}')
        self.assertNotContains(response, f'TXN-{accepted.pk:04d}')
        self.assertNotContains(response, f'TXN-{declined.pk:04d}')

        self.assertTrue(BloodRequest.objects.filter(pk=completed.pk).exists())
        self.assertTrue(BloodRequest.objects.filter(pk=failed.pk).exists())
        self.assertTrue(BloodRequest.objects.filter(pk=expired.pk).exists())

    def test_requester_history_navigation_changes_button_label(self):
        dashboard_response = self.client.get('/requester/')
        self.assertContains(
            dashboard_response,
            'href="/requester/?view=history">History of Records</a>',
        )
        self.assertContains(dashboard_response, '<h3>Blood Requests</h3>')

        history_response = self.client.get('/requester/?view=history')
        self.assertContains(
            history_response,
            'href="/requester/">Blood Requests</a>',
        )
        self.assertContains(history_response, '<h3>History of Records</h3>')

    def test_donor_history_uses_the_shared_history_row(self):
        self.create_request(BloodRequest.RequestStatus.COMPLETED)
        self.client.force_login(self.donor)

        response = self.client.get('/donor/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'History Requester')
        self.assertContains(response, 'Complete')
        self.assertContains(response, 'See Details')
        self.assertNotContains(response, 'rqm-modal-history')
