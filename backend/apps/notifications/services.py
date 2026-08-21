"""Creating and dispatching notifications.

Callers never talk to a provider directly. They call `notify(...)`, which persists one row
per channel and hands delivery to Celery, so no user-facing request ever waits on SMTP.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from typing import Any

from django.db import transaction

from apps.notifications import messages as message_templates
from apps.notifications.constants import (
    MAX_DELIVERY_ATTEMPTS,
    NotificationChannel,
    NotificationStatus,
)
from apps.notifications.models import Notification
from apps.notifications.providers import DeliveryError, get_provider

logger = logging.getLogger("ashflow.notifications")

DEFAULT_PATIENT_CHANNELS = (NotificationChannel.IN_APP, NotificationChannel.EMAIL)
DEFAULT_STAFF_CHANNELS = (NotificationChannel.IN_APP, NotificationChannel.EMAIL)


def notify(
    *,
    organization,
    notification_type: str,
    context: dict[str, Any],
    user=None,
    patient=None,
    channels: Sequence[str] | None = None,
    dispatch: bool = True,
) -> list[Notification]:
    """Create one notification per channel for a single recipient."""
    if user is None and patient is None:
        raise ValueError("A notification needs either a user or a patient recipient.")

    rendered = message_templates.render(notification_type, context)
    selected = tuple(
        channels or (DEFAULT_STAFF_CHANNELS if user is not None else DEFAULT_PATIENT_CHANNELS)
    )

    created: list[Notification] = []
    for channel in selected:
        notification = Notification(
            organization=organization,
            channel=channel,
            notification_type=notification_type,
            recipient_user=user,
            recipient_patient=patient,
            to_email=(user.email if user is not None else (patient.email or "")),
            to_phone=(
                (user.phone if user is not None else (patient.phone or ""))
                if channel == NotificationChannel.SMS
                else ""
            ),
            subject=rendered.subject,
            body=rendered.body,
            action_url=rendered.action_url,
            context=_safe_context(context),
        )
        if channel == NotificationChannel.EMAIL and not notification.to_email:
            notification.status = NotificationStatus.SKIPPED
            notification.last_error = "No email address on record."
        if channel == NotificationChannel.SMS and not notification.to_phone:
            notification.status = NotificationStatus.SKIPPED
            notification.last_error = "No phone number on record."
        notification.save()
        created.append(notification)

    if dispatch:
        pending = [n for n in created if n.status == NotificationStatus.PENDING]
        transaction.on_commit(lambda ids=[str(n.id) for n in pending]: _queue(ids))
    return created


def notify_many(
    *,
    organization,
    notification_type: str,
    context: dict[str, Any],
    users: Iterable = (),
    patients: Iterable = (),
    channels: Sequence[str] | None = None,
) -> list[Notification]:
    created: list[Notification] = []
    for user in users:
        created += notify(
            organization=organization,
            notification_type=notification_type,
            context=context,
            user=user,
            channels=channels,
        )
    for patient in patients:
        created += notify(
            organization=organization,
            notification_type=notification_type,
            context=context,
            patient=patient,
            channels=channels,
        )
    return created


def deliver(notification: Notification) -> bool:
    """Attempt delivery for one notification. Returns True when it was sent."""
    if notification.status == NotificationStatus.SENT:
        return True
    if notification.attempts >= MAX_DELIVERY_ATTEMPTS:
        notification.mark_failed("Maximum delivery attempts reached.")
        return False

    notification.attempts += 1
    notification.save(update_fields=["attempts", "updated_at"])

    try:
        reference = get_provider(notification.channel).send(notification)
    except DeliveryError as exc:
        notification.mark_failed(str(exc))
        logger.warning(
            "Notification delivery failed",
            extra={
                "context": {
                    "notification_id": str(notification.id),
                    "channel": notification.channel,
                    "attempt": notification.attempts,
                }
            },
        )
        return False
    except Exception as exc:  # noqa: BLE001 - unexpected transport failure
        notification.mark_failed(f"Unexpected transport error: {exc.__class__.__name__}")
        logger.exception("Notification transport raised", exc_info=exc)
        return False

    notification.context = {**notification.context, "provider_reference": reference}
    notification.mark_sent()
    return True


def _queue(notification_ids: list[str]) -> None:
    from apps.notifications.tasks import deliver_notification

    for notification_id in notification_ids:
        deliver_notification.delay(notification_id)


def _safe_context(context: dict[str, Any]) -> dict[str, Any]:
    """Persist only link-building context; never clinical values or secrets."""
    allowed = {
        "assignment_id",
        "submission_id",
        "patient_id",
        "form_version_id",
        "form_name",
        "patient_name",
        "patient_number",
        "organization_name",
        "due_at",
        "due_at_display",
    }
    return {key: value for key, value in context.items() if key in allowed}
