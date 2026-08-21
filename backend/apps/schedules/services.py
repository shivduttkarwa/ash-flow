"""Turning schedules into assignments.

Generation is idempotent by construction: each occurrence gets a deterministic
`period_key`, and a unique constraint on (schedule, patient, period_key) means a second
run — or two workers racing — cannot produce a duplicate.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.assignments.services import create_assignment
from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ConflictError, FormValidationError
from apps.common.utils import combine_local, get_timezone
from apps.schedules.constants import MAX_OCCURRENCES_PER_RUN
from apps.schedules.models import FormSchedule
from apps.schedules.recurrence import iter_occurrences, period_key

logger = logging.getLogger("ashflow.schedules")


def occurrence_due_at(schedule: FormSchedule, occurrence: date) -> datetime:
    """The instant an occurrence is due, in the schedule's own timezone."""
    return combine_local(occurrence, schedule.due_time, schedule.effective_timezone)


def upcoming_occurrences(schedule: FormSchedule, count: int = 5) -> list[datetime]:
    """Preview the next few due dates. Used by the schedule detail screen."""
    tz = get_timezone(schedule.effective_timezone)
    today = timezone.now().astimezone(tz).date()
    return [
        occurrence_due_at(schedule, occurrence)
        for occurrence in iter_occurrences(
            frequency=schedule.frequency,
            start_date=schedule.start_date,
            end_date=schedule.end_date,
            window_start=today,
            window_end=today + timedelta(days=180),
            weekday=schedule.weekday,
            day_of_month=schedule.day_of_month,
            interval_days=schedule.interval_days,
            limit=count,
        )
    ]


def validate_schedule_rule(data: dict[str, Any]) -> None:
    """Frequency-specific required fields, checked before the row is written."""
    from apps.schedules.constants import ScheduleFrequency

    frequency = data.get("frequency")
    errors: dict[str, list[str]] = {}
    if frequency in {ScheduleFrequency.WEEKLY, ScheduleFrequency.BIWEEKLY}:
        if data.get("weekday") is None:
            errors["weekday"] = ["Choose which day of the week this form is due."]
    elif frequency == ScheduleFrequency.MONTHLY:
        if data.get("day_of_month") is None:
            errors["day_of_month"] = ["Choose which day of the month this form is due."]
    elif frequency == ScheduleFrequency.CUSTOM:
        if not data.get("interval_days"):
            errors["interval_days"] = ["Set how many days apart the form repeats."]
    if errors:
        raise FormValidationError("Please complete the recurrence settings.", fields=errors)


def run_schedule(
    schedule: FormSchedule, *, now: datetime | None = None, request=None
) -> dict[str, Any]:
    """Materialise every occurrence whose lead time has arrived."""
    moment = now or timezone.now()
    tz = get_timezone(schedule.effective_timezone)
    today = moment.astimezone(tz).date()

    version = schedule.resolve_version()
    if version is None:
        logger.warning("Schedule %s has no publishable version; skipping", schedule.id)
        return {"created": 0, "skipped": 0, "reason": "no-published-version"}

    window_start = today - timedelta(days=1)
    window_end = today + timedelta(days=schedule.lead_time_days)
    occurrences = list(
        iter_occurrences(
            frequency=schedule.frequency,
            start_date=schedule.start_date,
            end_date=schedule.end_date,
            window_start=window_start,
            window_end=window_end,
            weekday=schedule.weekday,
            day_of_month=schedule.day_of_month,
            interval_days=schedule.interval_days,
            limit=MAX_OCCURRENCES_PER_RUN,
        )
    )
    if not occurrences:
        _stamp_run(schedule, moment, 0)
        return {"created": 0, "skipped": 0, "occurrences": 0}

    patients = list(schedule.eligible_patients())
    created = 0
    skipped = 0

    for occurrence in occurrences:
        due_at = occurrence_due_at(schedule, occurrence)
        expires_at = (
            due_at + timedelta(days=schedule.expires_after_days)
            if schedule.expires_after_days
            else None
        )
        key = period_key(occurrence)
        for patient in patients:
            try:
                with transaction.atomic():
                    create_assignment(
                        organization=schedule.organization,
                        patient=patient,
                        form_version=version,
                        due_at=due_at,
                        expires_at=expires_at,
                        instructions=schedule.instructions,
                        assigned_by=schedule.created_by,
                        schedule=schedule,
                        period_key=key,
                        allow_duplicate=True,
                        send_notification=schedule.notify_on_assign,
                        request=request,
                    )
                created += 1
            except (ConflictError, IntegrityError, FormValidationError):
                # Already generated for this occurrence, or the patient is not assignable.
                skipped += 1

    _stamp_run(schedule, moment, created)
    record_audit(
        action=AuditAction.SCHEDULE_RUN,
        organization=schedule.organization,
        resource=schedule,
        metadata={
            "created": created,
            "skipped": skipped,
            "occurrences": len(occurrences),
            "form_version_id": str(version.id),
        },
    )
    return {
        "created": created,
        "skipped": skipped,
        "occurrences": len(occurrences),
    }


def _stamp_run(schedule: FormSchedule, moment: datetime, created: int) -> None:
    schedule.last_run_at = moment
    schedule.last_generated_count = created
    schedule.save(update_fields=["last_run_at", "last_generated_count", "updated_at"])


def run_all_due(*, now: datetime | None = None) -> dict[str, int]:
    """Entry point used by Celery Beat."""
    totals = {"schedules": 0, "created": 0, "skipped": 0}
    queryset = (
        FormSchedule.objects.active()
        .select_related("organization", "form_template", "pinned_version")
        .order_by("created_at")
    )
    for schedule in queryset.iterator(chunk_size=50):
        if schedule.organization.status != "ACTIVE":
            continue
        result = run_schedule(schedule, now=now)
        totals["schedules"] += 1
        totals["created"] += result.get("created", 0)
        totals["skipped"] += result.get("skipped", 0)
    return totals
