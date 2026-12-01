"""Join the saved-notification migration branch with the current schema."""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0017_appnotification'),
        ('accounts', '0028_remove_id_verification'),
    ]

    operations = []
