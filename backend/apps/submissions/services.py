"""Submission workflow: draft, submit, review, reopen.

The submit path is a single transaction. Either the submission row, the assignment status
change and the audit entry all land, or none of them do — there is no state in which a
patient believes they submitted but the clinic sees nothing.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.assignments.constants import AssignmentStatus
from apps.assignments.models import FormAssignment
from apps.assignments.services import assignment_context
from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ConflictError, FormValidationError
from apps.forms.validation import clean_draft, validate_answers
from apps.notifications.constants import NotificationType
from apps.notifications.services import notify, notify_many
from apps.organizations.constants import MembershipRole, MembershipStatus
from apps.submissions.constants import SubmissionStatus
from apps.submissions.models import Submission, SubmissionDraft

logger = logging.getLogger("ashflow.submissions")


def get_or_create_draft(*, assignment: FormAssignment) -> SubmissionDraft:
    draft, _ = SubmissionDraft.objects.get_or_create(
        assignment=assignment,
        defaults={
            "organization": assignment.organization,
            "patient": assignment.patient,
            "form_version": assignment.form_version,
        },
    )
    return draft


@transaction.atomic
def save_draft(
    *,
    assignment: FormAssignment,
    answers: dict[str, Any],
    current_section: int = 0,
    request=None,
) -> SubmissionDraft:
    """Autosave. Deliberately permissive: partial and in-progress values are expected."""
    if not assignment.can_accept_submission():
        raise ConflictError("This form is no longer accepting changes.")

    draft = get_or_create_draft(assignment=assignment)
    draft.answers = clean_draft(assignment.form_version.schema, answers)
    draft.current_section = max(int(current_section or 0), 0)
    draft.touch()
    draft.save(
        update_fields=[
            "answers",
            "current_section",
            "last_saved_at",
            "save_count",
            "updated_at",
        ]
    )

    if assignment.status in (AssignmentStatus.PENDING,):
        assignment.started_at = assignment.started_at or timezone.now()
        assignment.transition_to(AssignmentStatus.IN_PROGRESS, fields=["started_at"])
    return draft


@transaction.atomic
def submit(
    *,
    assignment: FormAssignment,
    answers: dict[str, Any],
    submitted_by_patient: bool = True,
    submitted_by_user=None,
    request=None,
) -> Submission:
    """Validate and persist a completed form."""
    locked = (
        FormAssignment.objects.select_for_update()
        .select_related("form_version", "patient", "organization", "form_template")
        .get(pk=assignment.pk)
    )

    if not locked.can_accept_submission():
        if locked.is_expired:
            raise ConflictError("The submission window for this form has closed.")
        raise ConflictError("This form has already been submitted.")

    version = locked.form_version
    result = validate_answers(
        version.schema,
        answers,
        file_resolver=lambda ids: _resolve_documents(locked, ids),
    )
    if not result.is_valid:
        raise FormValidationError("Please correct the highlighted fields.", fields=result.errors)

    previous = Submission.objects.filter(assignment=locked, is_current=True).first()
    revision = (previous.revision + 1) if previous else 1
    if previous is not None:
        previous.is_current = False
        previous.status = SubmissionStatus.SUPERSEDED
        previous.save(update_fields=["is_current", "status", "updated_at"])

    submission = Submission.objects.create(
        organization=locked.organization,
        patient=locked.patient,
        assignment=locked,
        form_version=version,
        revision=revision,
        answers=result.cleaned,
        answered_field_count=len(result.cleaned),
        submitted_at=timezone.now(),
        submitted_by_patient=submitted_by_patient,
        submitted_by_user=submitted_by_user,
        status=SubmissionStatus.SUBMITTED,
    )

    locked.submitted_at = submission.submitted_at
    locked.completed_at = submission.submitted_at
    locked.transition_to(AssignmentStatus.SUBMITTED, fields=["submitted_at", "completed_at"])

    _attach_documents(locked, submission)

    record_audit(
        action=AuditAction.SUBMISSION_CREATED,
        organization=locked.organization,
        request=request,
        actor_patient=locked.patient if submitted_by_patient else None,
        actor_user=submitted_by_user,
        resource=submission,
        metadata={
            "assignment_id": str(locked.id),
            "form_version_id": str(version.id),
            "revision": revision,
            "answer_count": submission.answered_field_count,
        },
    )

    SubmissionDraft.objects.filter(assignment=locked).delete()

    # The notification rows are written inside this transaction so a rolled back submit
    # leaves none behind; `notify()` defers only the delivery attempt to after commit.
    _notify_reviewers(submission)
    return submission


def _notify_reviewers(submission: Submission) -> None:
    """Tell the staff who can act on it, never the whole organization."""
    from apps.organizations.models import Membership

    recipients = [
        membership.user
        for membership in Membership.objects.select_related("user").filter(
            organization=submission.organization,
            status=MembershipStatus.ACTIVE,
            role__in=(MembershipRole.OWNER, MembershipRole.ADMIN, MembershipRole.REVIEWER),
            user__is_active=True,
        )[:50]
    ]
    if not recipients:
        return
    context = assignment_context(submission.assignment)
    context["action_url"] = f"{_frontend()}/submissions/{submission.id}"
    context["submission_id"] = str(submission.id)
    notify_many(
        organization=submission.organization,
        notification_type=NotificationType.SUBMISSION_RECEIVED,
        context=context,
        users=recipients,
    )


def _frontend() -> str:
    from django.conf import settings

    return settings.FRONTEND_BASE_URL


def _resolve_documents(assignment: FormAssignment, ids: list[str]) -> dict[str, Any]:
    """Only documents uploaded for this assignment, by this patient, in this tenant count."""
    from apps.documents.models import Document

    documents = Document.objects.filter(
        id__in=[i for i in ids if _is_uuid(i)],
        organization=assignment.organization,
        patient=assignment.patient,
        assignment=assignment,
    )
    return {str(document.id): document for document in documents}


def _attach_documents(assignment: FormAssignment, submission: Submission) -> None:
    from apps.documents.models import Document

    referenced = [
        value
        for answer in submission.answers.values()
        if isinstance(answer, list)
        for value in answer
        if isinstance(value, str) and _is_uuid(value)
    ]
    if referenced:
        Document.objects.filter(id__in=referenced, organization=assignment.organization).update(
            assignment=assignment, updated_at=timezone.now()
        )


def _is_uuid(value: Any) -> bool:
    import uuid

    try:
        uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return False
    return True


@transaction.atomic
def start_review(*, submission: Submission, user, request=None) -> Submission:
    if submission.status not in (SubmissionStatus.SUBMITTED,):
        return submission
    submission.status = SubmissionStatus.UNDER_REVIEW
    submission.save(update_fields=["status", "updated_at"])
    submission.assignment.transition_to(AssignmentStatus.UNDER_REVIEW)
    return submission


@transaction.atomic
def review(*, submission: Submission, user, notes: str = "", request=None) -> Submission:
    """Mark a submission reviewed and close the assignment."""
    if submission.status == SubmissionStatus.REVIEWED:
        raise ConflictError("This submission has already been reviewed.")
    if not submission.is_current:
        raise ConflictError("Only the latest submission for an assignment can be reviewed.")

    submission.status = SubmissionStatus.REVIEWED
    submission.reviewed_by = user
    submission.reviewed_at = timezone.now()
    submission.review_notes = notes
    submission.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "review_notes", "updated_at"]
    )

    assignment = submission.assignment
    if assignment.status != AssignmentStatus.REVIEWED:
        assignment.completed_at = assignment.completed_at or timezone.now()
        assignment.transition_to(AssignmentStatus.REVIEWED, fields=["completed_at"])

    record_audit(
        action=AuditAction.SUBMISSION_REVIEWED,
        organization=submission.organization,
        request=request,
        actor_user=user,
        resource=submission,
        metadata={"assignment_id": str(assignment.id), "has_notes": bool(notes)},
    )

    context = assignment_context(assignment)
    context["submission_id"] = str(submission.id)
    notify(
        organization=submission.organization,
        notification_type=NotificationType.SUBMISSION_REVIEWED,
        patient=submission.patient,
        context=context,
    )
    return submission


@transaction.atomic
def reopen(*, submission: Submission, user, reason: str = "", request=None) -> Submission:
    """Send a submission back to the patient for correction, keeping the original intact."""
    if not submission.is_current:
        raise ConflictError("Only the latest submission for an assignment can be reopened.")

    assignment = submission.assignment
    assignment.reopen_count += 1
    assignment.transition_to(AssignmentStatus.REOPENED, fields=["reopen_count"])

    submission.reopened_at = timezone.now()
    submission.reopened_by = user
    submission.reopen_reason = reason[:300]
    submission.save(update_fields=["reopened_at", "reopened_by", "reopen_reason", "updated_at"])

    draft = get_or_create_draft(assignment=assignment)
    draft.answers = dict(submission.answers)
    draft.form_version = submission.form_version
    draft.touch()
    draft.save(
        update_fields=[
            "answers",
            "form_version",
            "last_saved_at",
            "save_count",
            "updated_at",
        ]
    )

    record_audit(
        action=AuditAction.SUBMISSION_REOPENED,
        organization=submission.organization,
        request=request,
        actor_user=user,
        resource=submission,
        metadata={"assignment_id": str(assignment.id), "reason": reason[:120]},
    )

    context = assignment_context(assignment)
    context["reason"] = reason
    context["submission_id"] = str(submission.id)
    notify(
        organization=submission.organization,
        notification_type=NotificationType.SUBMISSION_REOPENED,
        patient=submission.patient,
        context=context,
    )
    return submission


def compare(submissions: list[Submission]) -> dict[str, Any]:
    """Build a side-by-side view of the same questions across submissions."""
    if not submissions:
        return {"fields": [], "submissions": []}

    ordered = sorted(submissions, key=lambda item: item.submitted_at)
    seen: dict[str, dict[str, Any]] = {}
    for submission in ordered:
        for section in submission.form_version.schema.get("sections", []):
            for field in section.get("fields", []):
                if field["key"] not in seen:
                    seen[field["key"]] = {
                        "key": field["key"],
                        "label": field["label"],
                        "type": field["type"],
                        "unit": field.get("unit", ""),
                        "section": section["title"],
                    }

    return {
        "submissions": [
            {
                "id": str(submission.id),
                "submitted_at": submission.submitted_at,
                "form_version": submission.form_version.version,
                "status": submission.status,
            }
            for submission in ordered
        ],
        "fields": [
            {
                **meta,
                "values": [submission.answers.get(key, None) for submission in ordered],
            }
            for key, meta in seen.items()
        ],
    }
