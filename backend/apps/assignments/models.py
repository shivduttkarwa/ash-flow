"""Form assignments: one form version handed to one patient, with a due date."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.assignments.constants import (
    OPEN_ASSIGNMENT_STATUSES,
    AssignmentPriority,
    AssignmentStatus,
    can_transition,
)
from apps.common.exceptions import InvalidStateTransition
from apps.common.models import OrganizationOwnedModel


class FormAssignmentQuerySet(models.QuerySet):
    def open(self) -> FormAssignmentQuerySet:
        return self.filter(status__in=OPEN_ASSIGNMENT_STATUSES)

    def for_patient(self, patient) -> FormAssignmentQuerySet:
        return self.filter(patient=patient)

    def due_before(self, moment) -> FormAssignmentQuerySet:
        return self.filter(due_at__isnull=False, due_at__lt=moment)

    def with_related(self) -> FormAssignmentQuerySet:
        return self.select_related(
            "patient", "form_version", "form_version__template", "form_template", "assigned_by"
        )


class FormAssignment(OrganizationOwnedModel):
    """The unit of work handed to a patient.

    `form_template` is denormalised from `form_version.template` so lists can filter by
    form across versions without a join, and so duplicate protection can be expressed at
    the form level rather than per version.
    """

    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.CASCADE, related_name="assignments"
    )
    form_version = models.ForeignKey(
        "forms.FormVersion", on_delete=models.PROTECT, related_name="assignments"
    )
    form_template = models.ForeignKey(
        "forms.FormTemplate", on_delete=models.PROTECT, related_name="assignments"
    )
    schedule = models.ForeignKey(
        "schedules.FormSchedule",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments",
    )
    period_key = models.CharField(
        max_length=32,
        blank=True,
        help_text="Occurrence identifier used to make schedule generation idempotent.",
    )
    access = models.ForeignKey(
        "patients.PatientAccess",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments",
        help_text="Secure portal credential the patient uses to reach this assignment.",
    )

    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_assignments",
    )
    assigned_at = models.DateTimeField(default=timezone.now, db_index=True)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    expires_at = models.DateTimeField(
        null=True, blank=True, help_text="After this moment the form can no longer be submitted."
    )

    status = models.CharField(
        max_length=16,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.PENDING,
        db_index=True,
    )
    priority = models.CharField(
        max_length=8, choices=AssignmentPriority.choices, default=AssignmentPriority.NORMAL
    )
    instructions = models.TextField(blank=True)

    started_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cancelled_assignments",
    )
    cancellation_reason = models.CharField(max_length=300, blank=True)

    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    overdue_notified_at = models.DateTimeField(null=True, blank=True)
    reopen_count = models.PositiveSmallIntegerField(default=0)

    objects = FormAssignmentQuerySet.as_manager()

    class Meta:
        db_table = "assignments_form_assignment"
        ordering = ["-assigned_at"]
        constraints = [
            # Makes the recurring scheduler idempotent: one assignment per occurrence.
            models.UniqueConstraint(
                fields=["schedule", "patient", "period_key"],
                condition=models.Q(schedule__isnull=False),
                name="uniq_assignment_per_schedule_occurrence",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "status"], name="assign_org_status_idx"),
            models.Index(fields=["organization", "due_at"], name="assign_org_due_idx"),
            models.Index(fields=["patient", "status"], name="assign_patient_status_idx"),
            models.Index(
                fields=["organization", "form_template", "-assigned_at"],
                name="assign_org_form_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.form_template_id} -> {self.patient_id} ({self.status})"

    # -- state -------------------------------------------------------------------------
    @property
    def is_open(self) -> bool:
        return self.status in OPEN_ASSIGNMENT_STATUSES

    @property
    def is_overdue(self) -> bool:
        return bool(self.due_at and self.due_at < timezone.now() and self.is_open)

    @property
    def is_expired(self) -> bool:
        return bool(self.expires_at and self.expires_at <= timezone.now())

    def can_accept_submission(self) -> bool:
        return self.is_open and not self.is_expired

    def transition_to(self, target: str, *, save: bool = True, fields: list[str] | None = None):
        if self.status == target:
            return self
        if not can_transition(self.status, target):
            raise InvalidStateTransition(
                f"An assignment cannot move from {self.status} to {target}."
            )
        self.status = target
        update_fields = ["status", "updated_at", *(fields or [])]
        if save:
            self.save(update_fields=sorted(set(update_fields)))
        return self
