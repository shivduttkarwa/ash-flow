"""Assignment lifecycle."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.assignments.constants import (
    DUPLICATE_BLOCKING_STATUSES,
    OPEN_ASSIGNMENT_STATUSES,
    AssignmentPriority,
    AssignmentStatus,
)
from apps.assignments.models import FormAssignment
from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ConflictError, FormValidationError
from apps.common.utils import localise
from apps.forms.services import assert_assignable
from apps.notifications.constants import NotificationType
from apps.notifications.services import notify
from apps.patients.constants import PatientStatus
from apps.patients.services import build_resume_url, usable_access_for

logger = logging.getLogger("ashflow.assignments")


def _due_display(assignment: FormAssignment) -> str:
    if not assignment.due_at:
        return ""
    local = localise(assignment.due_at, assignment.organization.timezone)
    return local.strftime("%a %d %b %Y, %I:%M %p").replace(" 0", " ")


def assignment_context(assignment: FormAssignment) -> dict[str, Any]:
    access = assignment.access or usable_access_for(assignment.patient)
    return {
        "patient_name": assignment.patient.first_name,
        "patient_number": assignment.patient.patient_number,
        "patient_id": str(assignment.patient_id),
        "form_name": assignment.form_template.name,
        "organization_name": assignment.organization.name,
        "assignment_id": str(assignment.id),
        "due_at": assignment.due_at.isoformat() if assignment.due_at else "",
        "due_at_display": _due_display(assignment),
        "action_url": build_resume_url(access, str(assignment.id)) if access else "",
    }


@transaction.atomic
def create_assignment(
    *,
    organization,
    patient,
    form_version,
    due_at: datetime | None = None,
    expires_at: datetime | None = None,
    priority: str = AssignmentPriority.NORMAL,
    instructions: str = "",
    assigned_by=None,
    schedule=None,
    period_key: str = "",
    allow_duplicate: bool = False,
    send_notification: bool = True,
    request=None,
) -> FormAssignment:
    """Assign one published form version to one patient."""
    if (
        patient.organization_id != organization.id
        or form_version.organization_id != organization.id
    ):
        raise FormValidationError(
            "The patient and form must belong to your organization.",
            fields={"patient": ["Not available in this organization."]},
        )
    if patient.status != PatientStatus.ACTIVE:
        raise FormValidationError(
            "Forms can only be assigned to active patients.",
            fields={"patient": ["This patient is not active."]},
        )
    assert_assignable(form_version)

    if not allow_duplicate:
        duplicate = FormAssignment.objects.filter(
            patient=patient,
            form_template=form_version.template,
            status__in=DUPLICATE_BLOCKING_STATUSES,
        ).first()
        if duplicate is not None:
            raise ConflictError(
                f"{patient.full_name} already has an open '{form_version.template.name}'. "
                "Cancel it first, or confirm you want a second copy.",
                code="DUPLICATE_ASSIGNMENT",
            )

    if due_at and expires_at and expires_at < due_at:
        raise FormValidationError(
            "The expiry must be on or after the due date.",
            fields={"expires_at": ["Must be after the due date."]},
        )

    assignment = FormAssignment(
        organization=organization,
        patient=patient,
        form_version=form_version,
        form_template=form_version.template,
        schedule=schedule,
        period_key=period_key,
        due_at=due_at,
        expires_at=expires_at,
        priority=priority,
        instructions=instructions,
        assigned_by=assigned_by,
        access=usable_access_for(patient),
    )
    try:
        assignment.save()
    except IntegrityError as exc:
        # The unique constraint on (schedule, patient, period_key) makes generation idempotent.
        raise ConflictError("This assignment already exists.", code="DUPLICATE_ASSIGNMENT") from exc

    record_audit(
        action=AuditAction.ASSIGNMENT_CREATED,
        organization=organization,
        request=request,
        actor_user=assigned_by,
        resource=assignment,
        metadata={
            "patient_id": str(patient.id),
            "form_version_id": str(form_version.id),
            "due_at": due_at.isoformat() if due_at else None,
            "schedule_id": str(schedule.id) if schedule else None,
        },
    )

    if send_notification:
        notify(
            organization=organization,
            notification_type=NotificationType.FORM_ASSIGNED,
            patient=patient,
            context=assignment_context(assignment),
        )
    return assignment


def bulk_assign(
    *,
    organization,
    patients: Iterable,
    form_version,
    assigned_by=None,
    request=None,
    **kwargs,
) -> dict[str, Any]:
    """Assign to many patients, reporting per-patient outcomes rather than failing as a batch."""
    created: list[FormAssignment] = []
    skipped: list[dict[str, str]] = []
    for patient in patients:
        try:
            created.append(
                create_assignment(
                    organization=organization,
                    patient=patient,
                    form_version=form_version,
                    assigned_by=assigned_by,
                    request=request,
                    **kwargs,
                )
            )
        except (ConflictError, FormValidationError) as exc:
            skipped.append(
                {
                    "patient_id": str(patient.id),
                    "patient_name": patient.full_name,
                    "reason": str(exc.detail),
                }
            )
    return {"created": created, "skipped": skipped}


@transaction.atomic
def cancel_assignment(*, assignment: FormAssignment, user=None, reason: str = "", request=None):
    if assignment.status not in OPEN_ASSIGNMENT_STATUSES:
        raise ConflictError("Only an open assignment can be cancelled.")
    assignment.cancelled_at = timezone.now()
    assignment.cancelled_by = user
    assignment.cancellation_reason = reason[:300]
    assignment.transition_to(
        AssignmentStatus.CANCELLED,
        fields=["cancelled_at", "cancelled_by", "cancellation_reason"],
    )
    record_audit(
        action=AuditAction.ASSIGNMENT_CANCELLED,
        organization=assignment.organization,
        request=request,
        actor_user=user,
        resource=assignment,
        metadata={"reason": reason[:120]},
    )
    return assignment


def update_assignment(*, assignment: FormAssignment, data: dict[str, Any], user=None, request=None):
    """Adjust due date, priority or instructions on an assignment the patient has not finished."""
    if assignment.status not in OPEN_ASSIGNMENT_STATUSES:
        raise ConflictError("Only an open assignment can be changed.")

    editable = {"due_at", "expires_at", "priority", "instructions"}
    changed = [key for key in data if key in editable and getattr(assignment, key) != data[key]]
    for key in changed:
        setattr(assignment, key, data[key])
    if assignment.due_at and assignment.expires_at and assignment.expires_at < assignment.due_at:
        raise FormValidationError(
            "The expiry must be on or after the due date.",
            fields={"expires_at": ["Must be after the due date."]},
        )
    if changed:
        if (
            assignment.status == AssignmentStatus.OVERDUE
            and assignment.due_at
            and not assignment.is_overdue
        ):
            assignment.status = AssignmentStatus.PENDING
            changed.append("status")
        assignment.save(update_fields=[*changed, "updated_at"])
        record_audit(
            action=AuditAction.ASSIGNMENT_UPDATED,
            organization=assignment.organization,
            request=request,
            actor_user=user,
            resource=assignment,
            metadata={"fields": changed},
        )
    return assignment


def mark_overdue(now: datetime | None = None) -> int:
    """Move past-due open assignments to OVERDUE and tell the patient once."""
    moment = now or timezone.now()
    candidates = (
        FormAssignment.objects.filter(
            status__in=(
                AssignmentStatus.PENDING,
                AssignmentStatus.IN_PROGRESS,
                AssignmentStatus.REOPENED,
            ),
            due_at__isnull=False,
            due_at__lt=moment,
        )
        .select_related("patient", "organization", "form_template", "access")
        .order_by("due_at")[:500]
    )

    changed = 0
    for assignment in candidates:
        with transaction.atomic():
            assignment.status = AssignmentStatus.OVERDUE
            assignment.save(update_fields=["status", "updated_at"])
            changed += 1
            record_audit(
                action=AuditAction.ASSIGNMENT_OVERDUE,
                organization=assignment.organization,
                resource=assignment,
                metadata={"due_at": assignment.due_at.isoformat()},
            )
            if assignment.overdue_notified_at is None:
                notify(
                    organization=assignment.organization,
                    notification_type=NotificationType.FORM_OVERDUE,
                    patient=assignment.patient,
                    context=assignment_context(assignment),
                )
                assignment.overdue_notified_at = timezone.now()
                assignment.save(update_fields=["overdue_notified_at", "updated_at"])
    return changed


def expire_stale(now: datetime | None = None) -> int:
    """Close assignments whose submission window has passed."""
    moment = now or timezone.now()
    stale = FormAssignment.objects.filter(
        status__in=OPEN_ASSIGNMENT_STATUSES, expires_at__isnull=False, expires_at__lt=moment
    ).order_by("expires_at")[:500]

    changed = 0
    for assignment in stale:
        assignment.status = AssignmentStatus.EXPIRED
        assignment.save(update_fields=["status", "updated_at"])
        record_audit(
            action=AuditAction.ASSIGNMENT_EXPIRED,
            organization=assignment.organization,
            resource=assignment,
        )
        changed += 1
    return changed


def send_reminders(now: datetime | None = None) -> int:
    """One reminder per assignment, inside its schedule's reminder window."""
    moment = now or timezone.now()
    due_window_end = moment + timedelta(hours=72)
    candidates = (
        FormAssignment.objects.filter(
            status__in=(
                AssignmentStatus.PENDING,
                AssignmentStatus.IN_PROGRESS,
                AssignmentStatus.REOPENED,
            ),
            due_at__isnull=False,
            due_at__gt=moment,
            due_at__lte=due_window_end,
            reminder_sent_at__isnull=True,
        )
        .select_related("patient", "organization", "form_template", "schedule", "access")
        .order_by("due_at")[:500]
    )

    sent = 0
    for assignment in candidates:
        schedule = assignment.schedule
        if schedule is not None and not schedule.send_reminders:
            continue
        hours_before = schedule.reminder_hours_before if schedule is not None else 24
        if assignment.due_at - timedelta(hours=hours_before) > moment:
            continue
        notify(
            organization=assignment.organization,
            notification_type=NotificationType.FORM_REMINDER,
            patient=assignment.patient,
            context=assignment_context(assignment),
        )
        assignment.reminder_sent_at = timezone.now()
        assignment.save(update_fields=["reminder_sent_at", "updated_at"])
        sent += 1
    return sent
