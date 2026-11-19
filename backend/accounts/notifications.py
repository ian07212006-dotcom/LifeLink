"""Email notifications for LifeLink request events."""

import smtplib

from django.conf import settings
from django.core.mail import send_mail


def email_requester_on_acceptance(blood_request):
    """Notify the requester after a donor accepts; return whether it was sent."""
    recipient = (blood_request.requester.email or '').strip()
    if not recipient:
        return False

    donor_profile = getattr(blood_request.donor, 'account_profile', None)
    donor_name = donor_profile.full_name if donor_profile else blood_request.donor.get_username()
    subject = 'LifeLink: A donor accepted your blood request'
    body = (
        f"Hello,\n\n{donor_name} accepted your {blood_request.blood_type.code} blood request.\n"
        f"Hospital: {blood_request.hospital_name}\n"
        f"Donation time: {blood_request.donation_time:%B %d, %Y at %I:%M %p}\n\n"
        'Please sign in to LifeLink to view the request details and coordinate with the donor.'
    )
    try:
        return send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [recipient],
            fail_silently=False,
        ) == 1
    except (smtplib.SMTPException, OSError):
        return False
