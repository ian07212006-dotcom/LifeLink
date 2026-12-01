from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0022_accountprofile_inactive_reasons'),
    ]

    operations = [
        migrations.AddField(
            model_name='bloodrequest',
            name='reschedule_status',
            field=models.CharField(
                blank=True,
                choices=[
                    ('pending', 'Pending'),
                    ('accepted', 'Accepted'),
                    ('rejected', 'Rejected'),
                ],
                max_length=20,
            ),
        ),
    ]
