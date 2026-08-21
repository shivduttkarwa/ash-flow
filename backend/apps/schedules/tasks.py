"""Recurring schedule tasks."""

from __future__ import annotations

import logging

from celery import shared_task

from apps.assignments.services import send_reminders
from apps.schedules.services import run_all_due

logger = logging.getLogger("ashflow.schedules")


@shared_task(name="schedules.materialise_due_schedules")
def materialise_due_schedules() -> dict[str, int]:
    """Create assignments for every schedule whose lead time has arrived. Idempotent."""
    totals = run_all_due()
    if totals["created"]:
        logger.info(
            "Schedule run created %s assignments across %s schedules",
            totals["created"],
            totals["schedules"],
        )
    return totals


@shared_task(name="schedules.send_due_reminders")
def send_due_reminders() -> int:
    sent = send_reminders()
    if sent:
        logger.info("Sent %s form reminders", sent)
    return sent
