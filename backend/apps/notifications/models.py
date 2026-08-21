"""Notification records.

Every outbound message (and every in-app bell entry) is persisted before delivery is
attempted, so delivery can be retried, audited and shown in the UI. Bodies are rendered at
creation time from templates that only ever contain non-clinical content.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import OrganizationOwnedModel
from apps.notifications.constants import (
    NotificationChannel,
    NotificationStatus,
    NotificationType,
)


class NotificationQuerySet(models.QuerySet):
    def unread(self) -> NotificationQuerySet:
        return self.filter(read_at__isnull=True)

    def deliverable(self) -> NotificationQuerySet:
        return self.exclude(channel=NotificationChannel.IN_APP)


class Notification(OrganizationOwnedModel):
    channel = models.CharField(max_length=12, choices=NotificationChannel.choices)
    notification_type = models.CharField(max_length=32, choices=NotificationType.choices)

    recipient_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    recipient_patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    to_email = models.EmailField(blank=True)
    to_phone = models.CharField(max_length=32, blank=True)

    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    action_url = models.URLField(blank=True, max_length=500)

    status = models.CharField(
        max_length=12, choices=NotificationStatus.choices, default=NotificationStatus.PENDING
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=300, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    # Non-clinical context only: ids used to build links in the UI.
    context = models.JSONField(default=dict, blank=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "recipient_user", "-created_at"],
                name="notif_org_user_idx",
            ),
            models.Index(
                fields=["organization", "recipient_patient", "-created_at"],
                name="notif_org_patient_idx",
            ),
            models.Index(fields=["status", "channel"], name="notif_status_channel_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(recipient_user__isnull=False)
                | models.Q(recipient_patient__isnull=False),
                name="notification_has_a_recipient",
            )
        ]

    def __str__(self) -> str:
        return f"{self.notification_type} via {self.channel}"

    def mark_sent(self) -> None:
        self.status = NotificationStatus.SENT
        self.sent_at = timezone.now()
        self.save(update_fields=["status", "sent_at", "updated_at"])

    def mark_failed(self, error: str) -> None:
        self.status = NotificationStatus.FAILED
        self.last_error = error[:300]
        self.save(update_fields=["status", "last_error", "updated_at"])

    def mark_read(self) -> None:
        if self.read_at is None:
            self.read_at = timezone.now()
            self.save(update_fields=["read_at", "updated_at"])
