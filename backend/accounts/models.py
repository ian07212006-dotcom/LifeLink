from django.conf import settings
from django.db import models


class AccountProfile(models.Model):
    """LifeLink account fields shown in the shared navigation and profile panels."""

    class Role(models.TextChoices):
        REQUESTER = 'requester', 'Requester'
        DONOR = 'donor', 'Donor'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='account_profile',
    )
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=30)
    barangay = models.CharField(max_length=100, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices)
    account_status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.full_name} ({self.role})'


class BloodType(models.Model):
    """Blood-type lookup used by donor profiles and requester matching."""

    code = models.CharField(max_length=3, unique=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return self.code


class Barangay(models.Model):
    """Barangay lookup for account registration and location filtering."""

    name = models.CharField(max_length=100)
    city = models.CharField(max_length=100, default='Quezon City')

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['name', 'city'], name='unique_barangay_per_city'),
        ]

    def __str__(self):
        return f'{self.name}, {self.city}'


class RequesterProfile(models.Model):
    """Requester-specific patient relationship details."""

    class RequesterType(models.TextChoices):
        PATIENT = 'patient', 'Patient'
        REPRESENTATIVE = 'representative', 'Representative'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='requester_profile',
    )
    requester_type = models.CharField(max_length=20, choices=RequesterType.choices)
    relationship_to_patient = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f'Requester profile for user {self.user_id}'


class DonorProfile(models.Model):
    """Donor eligibility, availability, and map location shown on dashboards."""

    class Availability(models.TextChoices):
        AVAILABLE = 'available', 'Available'
        UNAVAILABLE = 'unavailable', 'Unavailable'

    class Eligibility(models.TextChoices):
        ELIGIBLE = 'eligible', 'Eligible by donation interval'
        COOLDOWN = 'cooldown', 'In donation cooldown'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='donor_profile',
    )
    blood_type = models.ForeignKey(BloodType, on_delete=models.PROTECT, related_name='donors')
    availability_status = models.CharField(
        max_length=20,
        choices=Availability.choices,
        default=Availability.AVAILABLE,
    )
    eligibility_status = models.CharField(max_length=20, choices=Eligibility.choices)
    last_donation_date = models.DateField(null=True, blank=True)
    # Optional coordinates so a requester can see donor pins next to the
    # hospital. Left empty when the donor's location is not known.
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    def __str__(self):
        return f'Donor profile for user {self.user_id}'


class BloodRequest(models.Model):
    """A request shown as a row and details dialog on both role dashboards."""

    class RequestStatus(models.TextChoices):
        PENDING = 'pending', 'In Progress'
        ACCEPTED = 'accepted', 'Accepted'
        DECLINED = 'declined', 'Declined'
        COMPLETED = 'completed', 'Completed'
        EXPIRED = 'expired', 'Expired'

    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_requests',
    )
    donor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_requests',
    )
    hospital_name = models.CharField(max_length=200)
    hospital_address = models.TextField()
    # Coordinates resolved from hospital_name through Nominatim. Blank when
    # geocoding could not find the hospital; the map then shows no pin rather
    # than a made-up location.
    hospital_latitude = models.FloatField(null=True, blank=True)
    hospital_longitude = models.FloatField(null=True, blank=True)
    relationship = models.CharField(max_length=100)
    blood_type = models.ForeignKey(BloodType, on_delete=models.PROTECT)
    urgency = models.CharField(max_length=20)  # Urgent / Not Urgent
    donation_time = models.DateTimeField()
    deadline = models.DateField()
    num_donors_needed = models.PositiveIntegerField(default=1)
    # Requester-authored notes shown in the details dialog before any reschedule.
    note = models.TextField(blank=True)
    # Donor proposal fields shown in the requester's Notes section.
    reschedule_date_time = models.DateTimeField(null=True, blank=True)
    reschedule_reason = models.TextField(blank=True)
    reschedule_note = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=RequestStatus.choices,
        default=RequestStatus.PENDING,
    )
    # Ordered contact values rendered as communication channel cards in the dialog.
    communication_channels = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Request from {self.requester.username} to {self.donor.username} - {self.status}'
