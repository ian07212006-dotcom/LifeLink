"""Add show_approval_page and registration_rejection_reason to AccountProfile."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0026_alter_accountprofile_registration_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='accountprofile',
            name='show_approval_page',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='accountprofile',
            name='registration_rejection_reason',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
    ]
