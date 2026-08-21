"""Submissions and their drafts.

A submission is immutable evidence of what a patient answered, bound to the exact
`FormVersion` it was rendered from. Reopening an assignment does not edit history: the
patient's next submit creates revision N+1 and the previous revision is marked superseded.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import OrganizationOwnedModel
from apps.submissions.constants import SubmissionStatus


class SubmissionQuerySet(models.QuerySet):
    def current(self) -> SubmissionQuerySet:
        return self.filter(is_current=True)

    def with_related(self) -> SubmissionQuerySet:
        return self.select_related(
            "patient",
            "assignment",
            "form_version",
            "form_version__template",
            "reviewed_by",
        )


class Submission(OrganizationOwnedModel):
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.CASCADE, related_name="submissions"
    )
    assignment = models.ForeignKey(
        "assignments.FormAssignment", on_delete=models.CASCADE, related_name="submissions"
    )
    form_version = models.ForeignKey(
        "forms.FormVersion", on_delete=models.PROTECT, related_name="submissions"
    )
    revision = models.PositiveSmallIntegerField(default=1)
    is_current = models.BooleanField(default=True, db_index=True)

    answers = models.JSONField(default=dict)
    answered_field_count = models.PositiveSmallIntegerField(default=0)

    status = models.CharField(
        max_length=16,
        choices=SubmissionStatus.choices,
        default=SubmissionStatus.SUBMITTED,
        db_index=True,
    )
    submitted_at = models.DateTimeField(default=timezone.now, db_index=True)
    submitted_by_patient = models.BooleanField(default=True)
    submitted_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submissions_entered",
        help_text="Set when a staff member entered the form on the patient's behalf.",
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_submissions",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    reopened_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reopened_submissions",
    )
    reopen_reason = models.CharField(max_length=300, blank=True)

    objects = SubmissionQuerySet.as_manager()

    class Meta:
        db_table = "submissions_submission"
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["assignment", "revision"], name="uniq_submission_revision"
            ),
            models.UniqueConstraint(
                fields=["assignment"],
                condition=models.Q(is_current=True),
                name="one_current_submission_per_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "-submitted_at"], name="submission_org_date_idx"),
            models.Index(fields=["organization", "status"], name="submission_org_status_idx"),
            models.Index(fields=["patient", "-submitted_at"], name="submission_patient_idx"),
        ]

    def __str__(self) -> str:
        return f"submission {self.id} rev {self.revision}"

    @property
    def is_reviewed(self) -> bool:
        return self.status == SubmissionStatus.REVIEWED


class SubmissionDraft(OrganizationOwnedModel):
    """Autosaved, resumable answers for an assignment that has not been submitted yet."""

    assignment = models.OneToOneField(
        "assignments.FormAssignment", on_delete=models.CASCADE, related_name="draft"
    )
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="drafts")
    form_version = models.ForeignKey(
        "forms.FormVersion", on_delete=models.CASCADE, related_name="drafts"
    )
    answers = models.JSONField(default=dict, blank=True)
    current_section = models.PositiveSmallIntegerField(default=0)
    last_saved_at = models.DateTimeField(default=timezone.now)
    save_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "submissions_submission_draft"
        ordering = ["-last_saved_at"]
        indexes = [models.Index(fields=["patient", "-last_saved_at"], name="draft_patient_idx")]

    def __str__(self) -> str:
        return f"draft for {self.assignment_id}"

    def touch(self) -> None:
        self.last_saved_at = timezone.now()
        self.save_count += 1
