"""Delivery providers.

`NotificationProvider` is the extension point: adding WhatsApp or a different SMS vendor
means adding one class and one registry entry, with no changes to the calling code.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger("ashflow.notifications")


class DeliveryError(RuntimeError):
    """Raised when a provider could not deliver a message."""


class NotificationProvider(ABC):
    """A transport able to deliver one notification."""

    channel: str

    @abstractmethod
    def send(self, notification) -> str:
        """Deliver the notification. Returns a provider reference, raises DeliveryError."""

    def validate(self, notification) -> None:  # noqa: B027 - optional hook, no-op by default
        """Raise DeliveryError when the notification cannot be addressed."""


class EmailProvider(NotificationProvider):
    channel = "EMAIL"

    def validate(self, notification) -> None:
        if not notification.to_email:
            raise DeliveryError("No email address on record for this recipient.")

    def send(self, notification) -> str:
        self.validate(notification)
        message = EmailMultiAlternatives(
            subject=notification.subject or "Notification",
            body=notification.body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[notification.to_email],
        )
        message.attach_alternative(_as_html(notification), "text/html")
        sent = message.send(fail_silently=False)
        if not sent:
            raise DeliveryError("The email backend reported zero messages sent.")
        return f"email:{notification.to_email}"


class ConsoleSMSProvider(NotificationProvider):
    """Default SMS transport: logs the message instead of sending it.

    Keeps the SMS path fully wired end to end without requiring a paid provider.
    """

    channel = "SMS"

    def validate(self, notification) -> None:
        if not notification.to_phone:
            raise DeliveryError("No phone number on record for this recipient.")

    def send(self, notification) -> str:
        self.validate(notification)
        logger.info(
            "SMS to %s: %s",
            notification.to_phone,
            notification.body,
            extra={"context": {"notification_id": str(notification.id)}},
        )
        return f"console-sms:{notification.to_phone}"


class MemorySMSProvider(ConsoleSMSProvider):
    """Test transport: keeps messages in a list for assertions."""

    outbox: list[dict] = []

    def send(self, notification) -> str:
        self.validate(notification)
        self.outbox.append({"to": notification.to_phone, "body": notification.body})
        return f"memory-sms:{notification.to_phone}"


class TwilioSMSProvider(NotificationProvider):
    """Twilio REST transport.

    Uses the plain HTTP API so the SDK is not a hard dependency of the project.
    """

    channel = "SMS"
    endpoint = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

    def validate(self, notification) -> None:
        if not notification.to_phone:
            raise DeliveryError("No phone number on record for this recipient.")
        if not (settings.SMS_ACCOUNT_SID and settings.SMS_AUTH_TOKEN and settings.SMS_FROM_NUMBER):
            raise DeliveryError("SMS provider is not configured.")

    def send(self, notification) -> str:
        import base64
        import json
        import urllib.error
        import urllib.parse
        import urllib.request

        self.validate(notification)
        url = self.endpoint.format(sid=settings.SMS_ACCOUNT_SID)
        payload = urllib.parse.urlencode(
            {
                "To": notification.to_phone,
                "From": settings.SMS_FROM_NUMBER,
                "Body": notification.body,
            }
        ).encode()
        credentials = base64.b64encode(
            f"{settings.SMS_ACCOUNT_SID}:{settings.SMS_AUTH_TOKEN}".encode()
        ).decode()
        request = urllib.request.Request(  # noqa: S310 - fixed https endpoint
            url,
            data=payload,
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
                body = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            raise DeliveryError(f"SMS provider rejected the message ({exc.code}).") from exc
        except OSError as exc:
            raise DeliveryError("SMS provider is unreachable.") from exc
        return f"twilio:{body.get('sid', 'unknown')}"


class InAppProvider(NotificationProvider):
    """In-app notifications are already delivered once the row exists."""

    channel = "IN_APP"

    def send(self, notification) -> str:
        return f"in-app:{notification.id}"


SMS_PROVIDERS = {
    "console": ConsoleSMSProvider,
    "memory": MemorySMSProvider,
    "twilio": TwilioSMSProvider,
}


def get_provider(channel: str) -> NotificationProvider:
    if channel == "EMAIL":
        return EmailProvider()
    if channel == "SMS":
        provider = SMS_PROVIDERS.get(settings.SMS_PROVIDER, ConsoleSMSProvider)
        return provider()
    if channel == "IN_APP":
        return InAppProvider()
    raise DeliveryError(f"Unsupported notification channel: {channel}")


def _as_html(notification) -> str:
    from django.utils.html import escape

    paragraphs = "".join(
        f"<p style='margin:0 0 12px'>{escape(line)}</p>"
        for line in notification.body.splitlines()
        if line.strip()
    )
    button = ""
    if notification.action_url:
        button = (
            "<p style='margin:24px 0'>"
            f"<a href='{escape(notification.action_url)}' "
            "style='background:#0f766e;color:#fff;padding:10px 18px;border-radius:6px;"
            "text-decoration:none;display:inline-block'>Open</a></p>"
        )
    return (
        "<div style='font-family:system-ui,-apple-system,Segoe UI,sans-serif;"
        f"font-size:15px;line-height:1.55;color:#0f172a'>{paragraphs}{button}</div>"
    )
