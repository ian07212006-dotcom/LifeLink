import os
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from accounts.models import (
    AccountProfile,
    BloodType,
    Barangay,
    DonorProfile,
    DonorApplication,
    HospitalPersonnel,
    BloodRequest,
)


class Command(BaseCommand):
    help = 'Initialize administrator account and seed admin demo records safely'

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            default=os.getenv('ADMIN_USERNAME', 'admin'),
            help='Admin username (default: admin or ADMIN_USERNAME env var)',
        )
        parser.add_argument(
            '--password',
            default=os.getenv('ADMIN_PASSWORD', 'admin123'),
            help='Admin password (default: admin123 or ADMIN_PASSWORD env var)',
        )
        parser.add_argument(
            '--email',
            default=os.getenv('ADMIN_EMAIL', 'admin@lifelink.local'),
            help='Admin email address',
        )

    def handle(self, *args, **options):
        username = options['username'].strip()
        password = options['password']
        email = options['email'].strip()

        user = User.objects.filter(username=username).first()
        if user:
            user.set_password(password)
            user.email = email
            user.is_staff = True
            user.is_superuser = True
            user.save()
            self.stdout.write(self.style.SUCCESS(f'Updated existing admin account "{username}"'))
        else:
            user = User.objects.create_superuser(
                username=username,
                email=email,
                password=password,
            )
            self.stdout.write(self.style.SUCCESS(f'Created new admin superuser "{username}"'))

        # Ensure AccountProfile has admin role
        profile, created = AccountProfile.objects.update_or_create(
            user=user,
            defaults={
                'full_name': 'System Administrator',
                'phone_number': '0917-000-0001',
                'barangay': 'Central',
                'role': AccountProfile.Role.ADMIN,
                'account_status': AccountProfile.Status.ACTIVE,
            },
        )
        self.stdout.write(self.style.SUCCESS(f'Configured AccountProfile for "{username}" with role: {profile.role}'))

        # No fake demo records seeded automatically

    def _seed_reference_records(self):
        pass
