"""Notification channels, types and delivery states."""

from __future__ import annotations

from django.db import models


class NotificationChannel(models.TextChoices):
    IN_APP = "IN_APP", "In-app"
    EMAIL = "EMAIL", "Email"
    SMS = "SMS", "SMS"


class NotificationType(models.TextChoices):
    FORM_ASSIGNED = "FORM_ASSIGNED", "Form assigned"
    FORM_REMINDER = "FORM_REMINDER", "Form reminder"
    FORM_OVERDUE = "FORM_OVERDUE", "Form overdue"
    SUBMISSION_RECEIVED = "SUBMISSION_RECEIVED", "Submission received"
    SUBMISSION_REVIEWED = "SUBMISSION_REVIEWED", "Submission reviewed"
    SUBMISSION_REOPENED = "SUBMISSION_REOPENED", "Submission reopened"
    ACCESS_INVITATION = "ACCESS_INVITATION", "Patient access invitation"
    ACCESS_OTP = "ACCESS_OTP", "Patient access code"
    STAFF_INVITATION = "STAFF_INVITATION", "Staff invitation"
    PASSWORD_RESET = "PASSWORD_RESET", "Password reset"


class NotificationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    SENT = "SENT", "Sent"
    FAILED = "FAILED", "Failed"
    SKIPPED = "SKIPPED", "Skipped"


#: Notification types that are addressed to clinic staff rather than to a patient.
STAFF_TYPES = frozenset(
    {
        NotificationType.SUBMISSION_RECEIVED,
        NotificationType.STAFF_INVITATION,
        NotificationType.PASSWORD_RESET,
    }
)

MAX_DELIVERY_ATTEMPTS = 5
