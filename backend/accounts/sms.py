"""SMS provider adapters used by blood-request notifications."""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings


class SMSDeliveryError(Exception):
    """Raised when SMS is not configured or the provider rejects a message."""


def send_sms(phone_number, message):
    """Send one SMS with the provider configured in Django settings."""
    phone_number = phone_number.strip() if isinstance(phone_number, str) else phone_number
    if isinstance(phone_number, str) and re.fullmatch(r'09\d{9}', phone_number):
        phone_number = '+63' + phone_number[1:]
    elif isinstance(phone_number, str) and re.fullmatch(r'639\d{9}', phone_number):
        phone_number = '+' + phone_number
    if not isinstance(phone_number, str) or not re.fullmatch(r'\+[1-9]\d{7,14}', phone_number):
        raise ValueError('Phone number must use international format, such as +639171234567.')
    if not isinstance(message, str) or not message.strip():
        raise ValueError('Message must not be empty.')

    provider = getattr(settings, 'SMS_PROVIDER', 'textbee')
    if provider == 'textbee':
        payload = {'recipients': [phone_number], 'message': message.strip()}
        if settings.TEXTBEE_DEVICE_ID:
            payload['deviceId'] = settings.TEXTBEE_DEVICE_ID
        if settings.TEXTBEE_SIM_SUBSCRIPTION_ID:
            try:
                payload['simSubscriptionId'] = int(settings.TEXTBEE_SIM_SUBSCRIPTION_ID)
            except ValueError:
                raise SMSDeliveryError('TEXTBEE_SIM_SUBSCRIPTION_ID must be a number.') from None
        return _post_json(
            f"{settings.TEXTBEE_BASE_URL}/gateway/send-sms",
            payload,
            {'x-api-key': settings.TEXTBEE_API_KEY},
            'TextBee',
        )
    if provider == 'philsms':
        return _post_json(
            'https://app.philsms.com/api/v3/sms/send',
            {'recipient': phone_number, 'sender_id': settings.PHILSMS_SENDER_ID,
             'type': 'plain', 'message': message.strip()},
            {'Authorization': f'Bearer {settings.PHILSMS_API_TOKEN}'},
            'PhilSMS',
        )
    raise SMSDeliveryError('SMS_PROVIDER must be textbee or philsms.')


def _post_json(url, payload, headers, provider):
    if provider == 'TextBee' and not settings.TEXTBEE_API_KEY:
        raise SMSDeliveryError('TextBee is not configured. Set TEXTBEE_API_KEY in backend/.env.')
    if provider == 'PhilSMS' and (not settings.PHILSMS_API_TOKEN or not settings.PHILSMS_SENDER_ID):
        raise SMSDeliveryError('PhilSMS token and sender ID must be configured.')
    request = Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={**headers, 'Content-Type': 'application/json', 'Accept': 'application/json',
                 'User-Agent': 'LifeLink/1.0'},
        method='POST',
    )
    try:
        with urlopen(request, timeout=15) as response:
            body = response.read().decode('utf-8')
    except HTTPError as exc:
        raise SMSDeliveryError(f'{provider} rejected the SMS (HTTP {exc.code}).') from None
    except (URLError, TimeoutError):
        raise SMSDeliveryError(f'Could not reach {provider}. Check the connection and try again.') from None
    try:
        result = json.loads(body) if body else {}
    except json.JSONDecodeError:
        raise SMSDeliveryError(f'{provider} returned an unreadable response.') from None
    if provider == 'PhilSMS' and result.get('status') != 'success':
        raise SMSDeliveryError('PhilSMS did not accept the message.')
    return result
