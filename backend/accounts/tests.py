from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from accounts.models import AccountProfile, BloodRequest, BloodType, HospitalPersonnel


class DonorRescheduleTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.requester = user_model.objects.create_user(username='requester')
        self.donor = user_model.objects.create_user(username='donor')
        AccountProfile.objects.create(
            user=self.requester,
            full_name='Test Requester',
            phone_number='09123456789',
            role=AccountProfile.Role.REQUESTER,
        )
        AccountProfile.objects.create(
            user=self.donor,
            full_name='Test Donor',
            phone_number='09987654321',
            role=AccountProfile.Role.DONOR,
        )
        self.blood_type, _ = BloodType.objects.get_or_create(code='A+')
        self.original_time = timezone.now() + timedelta(days=2)
        self.blood_request = BloodRequest.objects.create(
            requester=self.requester,
            donor=self.donor,
            hospital_name='City Hospital',
            hospital_address='Quezon City',
            relationship='Parent',
            blood_type=self.blood_type,
            urgency='Urgent',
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

        self.assertContains(response, 'Rescheduled Date &amp; Time')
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
        )

        self.requester = user_model.objects.create_user(username='req_user')
        self.donor = user_model.objects.create_user(username='donor_user')
        AccountProfile.objects.create(user=self.requester, full_name='Req Person', phone_number='09111111111')
        AccountProfile.objects.create(user=self.donor, full_name='Donor Person', phone_number='09222222222')
        self.blood_type, _ = BloodType.objects.get_or_create(code='O+')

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
