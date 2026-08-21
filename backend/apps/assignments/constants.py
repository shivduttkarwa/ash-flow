"""Assignment states and the legal transitions between them."""

from __future__ import annotations

from django.db import models


class AssignmentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    SUBMITTED = "SUBMITTED", "Submitted"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    REVIEWED = "REVIEWED", "Reviewed"
    OVERDUE = "OVERDUE", "Overdue"
    EXPIRED = "EXPIRED", "Expired"
    CANCELLED = "CANCELLED", "Cancelled"
    REOPENED = "REOPENED", "Reopened"


class AssignmentPriority(models.TextChoices):
    LOW = "LOW", "Low"
    NORMAL = "NORMAL", "Normal"
    HIGH = "HIGH", "High"


#: States in which a patient may still open, draft or submit the form.
OPEN_ASSIGNMENT_STATUSES = (
    AssignmentStatus.PENDING,
    AssignmentStatus.IN_PROGRESS,
    AssignmentStatus.OVERDUE,
    AssignmentStatus.REOPENED,
)

#: States that count as "waiting on the patient" for duplicate protection.
DUPLICATE_BLOCKING_STATUSES = OPEN_ASSIGNMENT_STATUSES

#: States that count as completed by the patient.
COMPLETED_STATUSES = (
    AssignmentStatus.SUBMITTED,
    AssignmentStatus.UNDER_REVIEW,
    AssignmentStatus.REVIEWED,
)

#: Nothing further can happen to an assignment in one of these states.
TERMINAL_STATUSES = (AssignmentStatus.CANCELLED, AssignmentStatus.EXPIRED)

#: Explicit state machine. Anything not listed here is rejected.
ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    AssignmentStatus.PENDING: (
        AssignmentStatus.IN_PROGRESS,
        AssignmentStatus.SUBMITTED,
        AssignmentStatus.OVERDUE,
        AssignmentStatus.EXPIRED,
        AssignmentStatus.CANCELLED,
    ),
    AssignmentStatus.IN_PROGRESS: (
        AssignmentStatus.SUBMITTED,
        AssignmentStatus.OVERDUE,
        AssignmentStatus.EXPIRED,
        AssignmentStatus.CANCELLED,
    ),
    AssignmentStatus.OVERDUE: (
        AssignmentStatus.IN_PROGRESS,
        AssignmentStatus.SUBMITTED,
        AssignmentStatus.EXPIRED,
        AssignmentStatus.CANCELLED,
    ),
    AssignmentStatus.REOPENED: (
        AssignmentStatus.IN_PROGRESS,
        AssignmentStatus.SUBMITTED,
        AssignmentStatus.OVERDUE,
        AssignmentStatus.EXPIRED,
        AssignmentStatus.CANCELLED,
    ),
    AssignmentStatus.SUBMITTED: (
        AssignmentStatus.UNDER_REVIEW,
        AssignmentStatus.REVIEWED,
        AssignmentStatus.REOPENED,
    ),
    AssignmentStatus.UNDER_REVIEW: (
        AssignmentStatus.REVIEWED,
        AssignmentStatus.REOPENED,
        AssignmentStatus.SUBMITTED,
    ),
    AssignmentStatus.REVIEWED: (AssignmentStatus.REOPENED,),
    AssignmentStatus.EXPIRED: (AssignmentStatus.CANCELLED,),
    AssignmentStatus.CANCELLED: (),
}


def can_transition(current: str, target: str) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, ())
