"""Migration: Add registration_status to AccountProfile, add application_role
and rejection_reason to DonorApplication."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0024_bloodrequest_original_donation_time'),
    ]

    operations = [
        # AccountProfile: add registration_status
        migrations.AddField(
            model_name='accountprofile',
            name='registration_status',
            field=models.CharField(
                max_length=20,
                choices=[
                    ('pending', 'Pending Verification'),
                    ('approved', 'Approved'),
                    ('rejected', 'Rejected'),
                ],
                default='approved',  # existing accounts are already approved
            ),
        ),

        # DonorApplication: add application_role
        migrations.AddField(
            model_name='donorapplication',
            name='application_role',
            field=models.CharField(
                max_length=20,
                choices=[
                    ('donor', 'Donor'),
                    ('requester', 'Requester'),
                ],
                default='donor',
            ),
        ),

        # DonorApplication: add rejection_reason
        migrations.AddField(
            model_name='donorapplication',
            name='rejection_reason',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
    ]
