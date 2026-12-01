"""Service functions for donor activity and account-status management."""

import datetime

from django.utils import timezone

from .models import (
    AccountProfile,
    DonorApplication,
    DonorProfile,
    RequesterProfile,
)
from .notifications import (
    notify_account_marked_inactive,
    notify_account_reactivated,
    notify_inactivity_warning,
)


def _donor_account(user):
    try:
        account = user.account_profile
    except (AttributeError, AccountProfile.DoesNotExist):
        return None
    return account if account.role == AccountProfile.Role.DONOR else None


def has_approved_role(user, role):
    """Check that a user has an approved application/profile for a role."""
    if not user or not getattr(user, 'is_authenticated', False):
        return False

    account = AccountProfile.objects.filter(user=user).first()
    application = DonorApplication.objects.filter(
        user=user,
        application_role=role,
    ).order_by('-created_at', '-pk').first()
    if application:
        if application.status != DonorApplication.ApplicationStatus.APPROVED:
            return False
        return not (
            account
            and account.role == role
            and account.registration_status != AccountProfile.RegistrationStatus.APPROVED
        )

    if account and account.role == role:
        return account.registration_status == AccountProfile.RegistrationStatus.APPROVED

    profile_model = {
        AccountProfile.Role.DONOR: DonorProfile,
        AccountProfile.Role.REQUESTER: RequesterProfile,
    }.get(role)
    return bool(profile_model and profile_model.objects.filter(user=user).exists())


def record_donor_activity(user):
    """Record donor activity and restart the warning period after a visit."""
    if not user or not user.is_authenticated:
        return False

    account = _donor_account(user)
    if account is None:
        return False

    now = timezone.now()
    fields = []
    if not account.last_activity or (now - account.last_activity).total_seconds() >= 300:
        account.last_activity = now
        fields.append('last_activity')
    if account.inactivity_email_sent or account.inactivity_email_sent_at:
        account.inactivity_email_sent = False
        account.inactivity_email_sent_at = None
        fields.extend(['inactivity_email_sent', 'inactivity_email_sent_at'])
    if fields:
        account.save(update_fields=fields)
    return bool(fields)


def _send_inactive_notice(user, account):
    if not notify_account_marked_inactive(user):
        return False
    account.inactive_email_sent = True
    account.save(update_fields=['inactive_email_sent'])
    return True


def check_donor_inactivity():
    """Send a 7-day warning, then inactivate 3 days after that warning."""
    now = timezone.now()
    warning_cutoff = now - datetime.timedelta(days=7)
    grace_cutoff = now - datetime.timedelta(days=3)
    donor_accounts = AccountProfile.objects.filter(
        role=AccountProfile.Role.DONOR,
    ).select_related('user')

    result = {
        'warned': 0,
        'inactivated': 0,
        'warning_failed': 0,
        'inactive_notice_failed': 0,
    }

    for account in donor_accounts:
        if not account.last_activity:
            account.last_activity = account.user.last_login or account.created_at or now
            account.save(update_fields=['last_activity'])

        if account.account_status == AccountProfile.Status.ACTIVE:
            if account.last_activity <= warning_cutoff and not account.inactivity_email_sent:
                if notify_inactivity_warning(account.user):
                    account.inactivity_email_sent = True
                    account.inactivity_email_sent_at = now
                    account.save(update_fields=[
                        'inactivity_email_sent',
                        'inactivity_email_sent_at',
                    ])
                    result['warned'] += 1
                else:
                    result['warning_failed'] += 1
                continue

            if account.inactivity_email_sent:
                grace_started_at = account.inactivity_email_sent_at
                if grace_started_at is None:
                    grace_started_at = account.last_activity + datetime.timedelta(days=7)
                if grace_started_at <= grace_cutoff:
                    account.account_status = AccountProfile.Status.INACTIVE
                    account.inactive_since = now
                    account.inactive_email_sent = False
                    account.save(update_fields=[
                        'account_status',
                        'inactive_since',
                        'inactive_email_sent',
                    ])
                    result['inactivated'] += 1

        if (
            account.account_status == AccountProfile.Status.INACTIVE
            and not account.inactive_email_sent
            and not _send_inactive_notice(account.user, account)
        ):
            result['inactive_notice_failed'] += 1

    return result


def mark_donor_inactive(user, reason='', reason_other=''):
    """Manually inactivate a donor without changing their availability choice."""
    account = _donor_account(user)
    if account is None:
        return {'changed': False, 'email_sent': False}

    changed = account.account_status != AccountProfile.Status.INACTIVE
    if changed:
        account.account_status = AccountProfile.Status.INACTIVE
        account.inactive_since = timezone.now()
        account.inactive_email_sent = False
        account.inactive_reason = reason
        account.inactive_reason_other = (
            reason_other if reason == AccountProfile.InactivationReason.OTHER else ''
        )
        account.save(update_fields=[
            'account_status',
            'inactive_since',
            'inactive_email_sent',
            'inactive_reason',
            'inactive_reason_other',
        ])

    email_sent = account.inactive_email_sent or _send_inactive_notice(user, account)
    return {'changed': changed, 'email_sent': email_sent}


def reactivate_donor_account(user):
    """Reactivate an inactive donor while preserving donor-controlled availability."""
    account = _donor_account(user)
    if account is None or account.account_status == AccountProfile.Status.ACTIVE:
        return False

    now = timezone.now()
    account.account_status = AccountProfile.Status.ACTIVE
    account.reactivated_at = now
    account.inactivity_email_sent = False
    account.inactivity_email_sent_at = None
    account.inactive_email_sent = False
    account.inactive_since = None
    account.inactive_reason = ''
    account.inactive_reason_other = ''
    account.last_activity = now
    account.save(update_fields=[
        'account_status',
        'reactivated_at',
        'inactivity_email_sent',
        'inactivity_email_sent_at',
        'inactive_email_sent',
        'inactive_since',
        'inactive_reason',
        'inactive_reason_other',
        'last_activity',
    ])
    notify_account_reactivated(user)
    return True
