"""Email and saved in-app notifications for LifeLink request events."""

import smtplib

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import AppNotification


def _local_datetime_text(value, date_format):
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_current_timezone())
    return timezone.localtime(value).strftime(date_format)


def create_in_app_notification(user, kind, message, blood_request=None):
    """Save a dashboard notification for one LifeLink account."""
    if user is None:
        return None
    return AppNotification.objects.create(
        user=user,
        kind=kind,
        message=message,
        blood_request=blood_request,
    )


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
        f"Donation time: {_local_datetime_text(blood_request.donation_time, '%B %d, %Y at %I:%M %p')}\n\n"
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


def email_requester_on_reschedule(blood_request):
    """Notify the requester that the donor has proposed a new donation schedule."""
    recipient = (blood_request.requester.email or '').strip()
    if not recipient:
        return False

    donor_profile = getattr(blood_request.donor, 'account_profile', None)
    donor_name = donor_profile.full_name if donor_profile else blood_request.donor.get_username()
    proposed = blood_request.reschedule_date_time
    proposed_text = _local_datetime_text(proposed, '%B %d, %Y at %I:%M %p') if proposed else 'not specified'
    reason = blood_request.reschedule_reason or 'No reason provided.'
    subject = 'LifeLink: A donor requested to reschedule your blood donation'
    body = (
        f"Hello,\n\n{donor_name} has requested to reschedule your confirmed blood donation.\n\n"
        f"Proposed date & time: {proposed_text}\n"
        f"Reason: {reason}\n\n"
        "Please sign in to LifeLink to review the request and accept or reject the new schedule."
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False) == 1
    except (smtplib.SMTPException, OSError):
        return False


def email_donor_on_reschedule_accepted(blood_request):
    """Notify the donor that the requester accepted the reschedule request."""
    recipient = (blood_request.donor.email or '').strip()
    if not recipient:
        return False

    updated = blood_request.donation_time
    updated_text = _local_datetime_text(updated, '%B %d, %Y at %I:%M %p') if updated else 'not specified'
    subject = 'LifeLink: Your reschedule request was accepted'
    body = (
        f"Hello,\n\nThe requester has accepted your reschedule request.\n\n"
        f"Your donation is now scheduled for: {updated_text}\n"
        f"Hospital: {blood_request.hospital_name}\n\n"
        "Thank you for your flexibility and for being a LifeLink donor!"
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False) == 1
    except (smtplib.SMTPException, OSError):
        return False


def email_donor_on_reschedule_rejected(blood_request):
    """Notify the donor that the requester rejected the reschedule request."""
    recipient = (blood_request.donor.email or '').strip()
    if not recipient:
        return False

    original = blood_request.donation_time
    original_text = _local_datetime_text(original, '%B %d, %Y at %I:%M %p') if original else 'not specified'
    subject = 'LifeLink: Your reschedule request was rejected'
    body = (
        f"Hello,\n\nThe requester has rejected your reschedule request.\n\n"
        f"Your original confirmed schedule remains in effect: {original_text}\n"
        f"Hospital: {blood_request.hospital_name}\n\n"
        "Thank you for your understanding."
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False) == 1
    except (smtplib.SMTPException, OSError):
        return False


def notify_inactivity_warning(user):
    """Notify donor after 7 days of inactivity that they have 3 days grace period."""
    recipient = (user.email or '').strip()
    if not recipient:
        return False
    account_profile = getattr(user, 'account_profile', None)
    name = account_profile.full_name if account_profile and account_profile.full_name else user.get_username()
    subject = 'LifeLink: Inactivity Reminder - Keep Your Donor Status Active'
    body = (
        f"Hello {name},\n\n"
        "We noticed that you haven't been active on LifeLink for the past 7 days.\n\n"
        "To ensure patients in need find active donors, accounts with no activity for 10 days are temporarily set to Inactive status. "
        "You have 3 days remaining to keep your account active.\n\n"
        "Simply log in to your LifeLink account to maintain your active donor status:\n"
        "When active, you can receive life-saving blood donation requests from nearby hospitals and patients.\n\n"
        "Your account, donation history, and profile data will always remain completely safe.\n\n"
        "Warm regards,\n"
        "The LifeLink Team"
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False) == 1
    except (smtplib.SMTPException, OSError):
        return False


def notify_account_marked_inactive(user, reason='inactivity'):
    """Notify donor that their account has been marked inactive."""
    recipient = (user.email or '').strip()
    if not recipient:
        return False
    account_profile = getattr(user, 'account_profile', None)
    name = account_profile.full_name if account_profile and account_profile.full_name else user.get_username()
    subject = 'LifeLink: Your Donor Account Status is Now Inactive'
    body = (
        f"Hello {name},\n\n"
        "Your LifeLink donor account status has been set to Inactive due to extended inactivity.\n\n"
        "While inactive:\n"
        "- You will temporarily not receive new blood donation requests.\n"
        "- You will not appear in requester donor searches.\n\n"
        "IMPORTANT: Your account, profile details, and donation history have NOT been deleted and are fully preserved.\n\n"
        "How to reactivate:\n"
        "You can reactivate your account anytime! Simply log in to LifeLink with your credentials, and your account will automatically be restored to Active status.\n\n"
        "We hope to see you back soon helping save lives!\n\n"
        "Warm regards,\n"
        "The LifeLink Team"
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False) == 1
    except (smtplib.SMTPException, OSError):
        return False


def notify_role_application_approved(application):
    """Notify the user that their role registration has been approved."""
    recipient = (application.email or '').strip()
    if not recipient and application.user:
        recipient = (application.user.email or '').strip()
    if not recipient:
        return False

    role_label = application.application_role.capitalize() if application.application_role else 'Donor'
    name = application.full_name or (application.user.get_username() if application.user else 'Applicant')
    subject = f'LifeLink: Your {role_label} Registration Has Been Approved! ✔'
    body = (
        f"Hello {name},\n\n"
        f"Great news! Your LifeLink {role_label} registration has been reviewed and approved.\n\n"
        "You can now log in to your account and access your dashboard to start using LifeLink.\n\n"
        "Thank you for joining the LifeLink community!\n\n"
        "Warm regards,\n"
        "The LifeLink Team"
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=True) == 1
    except Exception:
        return False


def notify_role_application_rejected(application, rejection_reason=''):
    """Notify the user that their role registration has been rejected."""
    recipient = (application.email or '').strip()
    if not recipient and application.user:
        recipient = (application.user.email or '').strip()
    if not recipient:
        return False

    role_label = application.application_role.capitalize() if application.application_role else 'Donor'
    name = application.full_name or (application.user.get_username() if application.user else 'Applicant')
    reason_text = rejection_reason or application.rejection_reason or 'Your submitted information could not be verified.'
    subject = f'LifeLink: Your {role_label} Registration Status Update'
    body = (
        f"Hello {name},\n\n"
        f"We have reviewed your LifeLink {role_label} registration application.\n\n"
        "Unfortunately, we were unable to approve your registration at this time.\n\n"
        f"Reason:\n\"{reason_text}\"\n\n"
        "You may submit a new registration with updated information by logging in to your LifeLink account.\n\n"
        "If you believe this is an error or need assistance, please contact our support team.\n\n"
        "Regards,\n"
        "The LifeLink Team"
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=True) == 1
    except Exception:
        return False


def notify_account_reactivated(user):
    """Notify donor that their account has been reactivated."""
    recipient = (user.email or '').strip()
    if not recipient:
        return False
    account_profile = getattr(user, 'account_profile', None)
    name = account_profile.full_name if account_profile and account_profile.full_name else user.get_username()
    subject = 'LifeLink: Welcome Back! Your Account is Now Active'
    body = (
        f"Hello {name},\n\n"
        "Welcome back! Your LifeLink donor account has been successfully reactivated.\n\n"
        "Your status is now Active and you are eligible to receive blood donation requests according to your availability settings.\n\n"
        "You can adjust your Online/Offline availability anytime from your profile drawer.\n\n"
        "Thank you for being part of the LifeLink life-saving community!\n\n"
        "Warm regards,\n"
        "The LifeLink Team"
    )
    try:
        return send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient], fail_silently=False) == 1
    except (smtplib.SMTPException, OSError):
        return False
