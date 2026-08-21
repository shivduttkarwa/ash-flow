"""Recurring form schedules."""

from __future__ import annotations

from datetime import time

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import OrganizationOwnedModel
from apps.schedules.constants import (
    PatientSelection,
    ScheduleFrequency,
    VersionPolicy,
)
from apps.schedules.recurrence import describe


def default_due_time() -> time:
    return time(18, 0)


class FormScheduleQuerySet(models.QuerySet):
    def active(self) -> FormScheduleQuerySet:
        return self.filter(is_active=True)


class FormSchedule(OrganizationOwnedModel):
    """A rule that materialises assignments on a calendar.

    Occurrences are evaluated in `timezone` (defaulting to the organization's zone), so a
    "Monday 6pm" schedule means 6pm at the clinic, not 6pm UTC.
    """

    name = models.CharField(max_length=180)
    form_template = models.ForeignKey(
        "forms.FormTemplate", on_delete=models.PROTECT, related_name="schedules"
    )
    version_policy = models.CharField(
        max_length=20, choices=VersionPolicy.choices, default=VersionPolicy.LATEST_PUBLISHED
    )
    pinned_version = models.ForeignKey(
        "forms.FormVersion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pinned_schedules",
    )

    timezone = models.CharField(max_length=64, blank=True, help_text="Defaults to the clinic zone.")
    frequency = models.CharField(
        max_length=12, choices=ScheduleFrequency.choices, default=ScheduleFrequency.WEEKLY
    )
    weekday = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(6)], help_text="0 = Monday."
    )
    day_of_month = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    interval_days = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(365)]
    )

    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    due_time = models.TimeField(default=default_due_time)
    lead_time_days = models.PositiveSmallIntegerField(
        default=2,
        validators=[MaxValueValidator(30)],
        help_text="How many days before the due date the assignment is created.",
    )
    expires_after_days = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(365)],
        help_text="Days after the due date before the assignment can no longer be submitted.",
    )

    send_reminders = models.BooleanField(default=True)
    reminder_hours_before = models.PositiveSmallIntegerField(
        default=24, validators=[MaxValueValidator(720)]
    )
    notify_on_assign = models.BooleanField(default=True)

    patient_selection = models.CharField(
        max_length=12, choices=PatientSelection.choices, default=PatientSelection.SPECIFIC
    )
    patients = models.ManyToManyField("patients.Patient", blank=True, related_name="schedules")

    instructions = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_schedules",
    )
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_generated_count = models.PositiveIntegerField(default=0)

    objects = FormScheduleQuerySet.as_manager()

    class Meta:
        db_table = "schedules_form_schedule"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["organization", "is_active"], name="schedule_org_active_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F("start_date")),
                name="schedule_end_after_start",
            )
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def effective_timezone(self) -> str:
        return self.timezone or self.organization.timezone or "UTC"

    @property
    def cadence(self) -> str:
        return describe(
            frequency=self.frequency,
            weekday=self.weekday,
            day_of_month=self.day_of_month,
            interval_days=self.interval_days,
        )

    def resolve_version(self):
        """The form version a new occurrence should use."""
        if self.version_policy == VersionPolicy.PINNED and self.pinned_version_id:
            return self.pinned_version
        return self.form_template.current_version

    def eligible_patients(self):
        from apps.patients.constants import PatientStatus
        from apps.patients.models import Patient

        if self.patient_selection == PatientSelection.ALL_ACTIVE:
            return Patient.objects.filter(
                organization=self.organization, status=PatientStatus.ACTIVE
            )
        return self.patients.filter(status=PatientStatus.ACTIVE)
