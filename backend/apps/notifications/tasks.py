"""Asynchronous notification delivery."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.notifications.constants import MAX_DELIVERY_ATTEMPTS, NotificationStatus
from apps.notifications.models import Notification
from apps.notifications.services import deliver

logger = logging.getLogger("ashflow.notifications")


@shared_task(name="notifications.deliver", bind=True, max_retries=3, default_retry_delay=60)
def deliver_notification(self, notification_id: str) -> str:
    """Deliver a single notification. Idempotent: already-sent rows are a no-op."""
    notification = Notification.objects.filter(id=notification_id).first()
    if notification is None:
        return "missing"
    if notification.status == NotificationStatus.SENT:
        return "already-sent"
    return "sent" if deliver(notification) else "failed"


@shared_task(name="notifications.retry_failed")
def retry_failed_notifications() -> int:
    """Re-attempt failed deliveries that still have attempts left."""
    cutoff = timezone.now() - timedelta(minutes=5)
    stale = Notification.objects.filter(
        status=NotificationStatus.FAILED,
        attempts__lt=MAX_DELIVERY_ATTEMPTS,
        updated_at__lt=cutoff,
    ).exclude(channel="IN_APP")[:200]

    retried = 0
    for notification in stale:
        notification.status = NotificationStatus.PENDING
        notification.save(update_fields=["status", "updated_at"])
        deliver_notification.delay(str(notification.id))
        retried += 1
    if retried:
        logger.info("Requeued %s failed notifications", retried)
    return retried
