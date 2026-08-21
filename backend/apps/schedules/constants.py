"""Recurrence vocabulary."""

from __future__ import annotations

from django.db import models


class ScheduleFrequency(models.TextChoices):
    WEEKLY = "WEEKLY", "Weekly"
    BIWEEKLY = "BIWEEKLY", "Every two weeks"
    MONTHLY = "MONTHLY", "Monthly"
    CUSTOM = "CUSTOM", "Custom interval"


class PatientSelection(models.TextChoices):
    ALL_ACTIVE = "ALL_ACTIVE", "All active patients"
    SPECIFIC = "SPECIFIC", "Selected patients"


class VersionPolicy(models.TextChoices):
    LATEST_PUBLISHED = "LATEST_PUBLISHED", "Always use the latest published version"
    PINNED = "PINNED", "Always use one specific version"


WEEKDAY_LABELS = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)

#: Hard ceiling on occurrences generated in one pass, guarding against runaway schedules.
MAX_OCCURRENCES_PER_RUN = 60
