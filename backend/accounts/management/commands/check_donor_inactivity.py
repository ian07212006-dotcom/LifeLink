from django.core.management.base import BaseCommand
from accounts.services import check_donor_inactivity


class Command(BaseCommand):
    help = 'Sends donor inactivity warnings and processes expired grace periods.'

    def handle(self, *args, **options):
        result = check_donor_inactivity()
        self.stdout.write(
            self.style.SUCCESS(
                f"Donor inactivity check complete: {result['warned']} warned, "
                f"{result['inactivated']} marked inactive."
            )
        )
        failures = result['warning_failed'] + result['inactive_notice_failed']
        if failures:
            self.stderr.write(
                self.style.WARNING(
                    f"{failures} inactivity email(s) could not be sent; they will be retried."
                )
            )
