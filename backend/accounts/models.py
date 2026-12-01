from django.conf import settings
from django.db import models
from django.utils import timezone


class AccountProfile(models.Model):
    """LifeLink account fields shown in the shared navigation and profile panels."""

    class Role(models.TextChoices):
        REQUESTER = 'requester', 'Requester'
        DONOR = 'donor', 'Donor'
        ADMIN = 'admin', 'Admin'
        HOSPITAL_PERSONNEL = 'hospital_personnel', 'Hospital Personnel'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    class RegistrationStatus(models.TextChoices):
        PENDING = 'pending', 'Pending Verification'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    class InactivationReason(models.TextChoices):
        SEVEN_DAYS = 'inactive_7_days', 'Inactive for 7 consecutive days'
        NO_RESPONSE = 'no_response', 'No response after reminder'
        DONOR_REQUEST = 'requested_by_donor', 'Requested by donor'
        ACCOUNT_VIOLATION = 'account_violation', 'Account violation'
        OTHER = 'other', 'Other'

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
    registration_status = models.CharField(
        max_length=20,
        choices=RegistrationStatus.choices,
        default=RegistrationStatus.PENDING,
    )
    # Shown once on the user's first login after admin approval, then cleared.
    show_approval_page = models.BooleanField(default=False)
    # Stored on rejection so the rejected page can display it without a join.
    registration_rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Profile page fields (added for Settings/Profile feature)
    first_name = models.CharField(max_length=75, blank=True)
    surname = models.CharField(max_length=75, blank=True)
    middle_initial = models.CharField(max_length=10, blank=True)
    sex = models.CharField(max_length=20, blank=True)
    birthdate = models.DateField(null=True, blank=True)
    push_notification_enabled = models.BooleanField(default=True)
    profile_picture_data = models.TextField(blank=True)  # base64 data URL

    # Inactivity and activity tracking
    last_activity = models.DateTimeField(null=True, blank=True, default=timezone.now)
    inactivity_email_sent = models.BooleanField(default=False)
    inactivity_email_sent_at = models.DateTimeField(null=True, blank=True)
    inactive_email_sent = models.BooleanField(default=False)
    inactive_since = models.DateTimeField(null=True, blank=True)
    inactive_reason = models.CharField(
        max_length=32,
        choices=InactivationReason.choices,
        blank=True,
    )
    inactive_reason_other = models.TextField(blank=True)
    reactivated_at = models.DateTimeField(null=True, blank=True)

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

    @property
    def is_online(self):
        return self.availability_status in (self.Availability.AVAILABLE, 'available', 'Online', 'online')

    @property
    def is_active(self):
        try:
            return self.user.account_profile.account_status == AccountProfile.Status.ACTIVE
        except (AttributeError, AccountProfile.DoesNotExist):
            return False

    @property
    def availability_display(self):
        return 'Online' if self.is_online else 'Offline'

    def __str__(self):
        return f'Donor profile for user {self.user_id}'


class BloodRequest(models.Model):
    """A request shown as a row and details dialog on both role dashboards."""

    class RequestStatus(models.TextChoices):
        PENDING = 'pending', 'In Progress'
        ACCEPTED = 'accepted', 'Accepted'
        DECLINED = 'declined', 'Declined'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'
        EXPIRED = 'expired', 'Expired'

    class RescheduleStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'
        REJECTED = 'rejected', 'Rejected'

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
    # Snapshot of the confirmed schedule before the donor proposed a change,
    # so the original can still be displayed after an accepted reschedule.
    original_donation_time = models.DateTimeField(null=True, blank=True)
    # Lifecycle of the donor's reschedule proposal. Blank means no proposal.
    reschedule_status = models.CharField(
        max_length=20,
        choices=RescheduleStatus.choices,
        blank=True,
    )
    # Reason entered by hospital personnel when a donation fails verification.
    failure_reason = models.TextField(blank=True)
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

class DonorApplication(models.Model):
    """Role registration application (Donor or Requester) awaiting admin review/approval."""

    class ApplicationStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    class ApplicationRole(models.TextChoices):
        DONOR = 'donor', 'Donor'
        REQUESTER = 'requester', 'Requester'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='donor_applications',
    )
    # Role this application is for (donor or requester)
    application_role = models.CharField(
        max_length=20,
        choices=ApplicationRole.choices,
        default=ApplicationRole.DONOR,
    )
    full_name = models.CharField(max_length=150)
    formatted_name = models.CharField(max_length=150, blank=True)
    sex = models.CharField(max_length=20, default='Male')
    date_born = models.CharField(max_length=50, default='April 14, 2000')
    last_donated = models.CharField(max_length=50, default='January 17, 2026')
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=30)
    blood_type = models.ForeignKey(
        'BloodType',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='applications',
    )
    barangay = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, default='Quezon City')
    status = models.CharField(
        max_length=20,
        choices=ApplicationStatus.choices,
        default=ApplicationStatus.PENDING,
    )
    notes = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        bt = self.blood_type.code if self.blood_type else 'N/A'
        role = self.application_role or 'donor'
        return f'{self.full_name} ({role}/{bt}) - {self.status}'


class HospitalPersonnel(models.Model):
    """Hospital healthcare personnel/staff registered by administrator."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='hospital_personnel',
    )
    hospital_name = models.CharField(max_length=200)
    personnel_name = models.CharField(max_length=150)
    staff_role = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=30, blank=True)
    photo = models.FileField(upload_to='personnel/', null=True, blank=True)
    photo_data = models.TextField(blank=True)  # supports base64 data URLs for seamless image display
    created_at = models.DateTimeField(auto_now_add=True)


    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.personnel_name} ({self.staff_role}) - {self.hospital_name}'


class PasswordResetCode(models.Model):
    """Stores single-use 4-digit verification codes for password reset."""

    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.IntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        status = 'used' if self.is_used else 'active'
        return f'Reset code for {self.email} ({status})'


class SignupVerificationCode(models.Model):
    """Stores single-use 4-digit verification codes for signup email verification."""

    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.IntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        status = 'used' if self.is_used else 'active'
        return f'Signup code for {self.email} ({status})'


class AppNotification(models.Model):
    """A saved notification shown in the signed-in user's dashboard bell."""

    class Kind(models.TextChoices):
        INFO = 'info', 'Information'
        REQUEST = 'request', 'Blood request'
        SUCCESS = 'success', 'Accepted'
        DECLINED = 'declined', 'Declined'
        COMPLETE = 'complete', 'Donation result'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='lifelink_notifications',
    )
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.INFO)
    message = models.TextField()
    blood_request = models.ForeignKey(
        BloodRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} — {self.kind}'
