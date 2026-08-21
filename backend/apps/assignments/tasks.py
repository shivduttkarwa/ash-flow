"""Scheduled assignment maintenance. Every task is idempotent."""

from __future__ import annotations

import logging

from celery import shared_task

from apps.assignments.services import expire_stale, mark_overdue

logger = logging.getLogger("ashflow.assignments")


@shared_task(name="assignments.mark_overdue")
def mark_overdue_assignments() -> int:
    changed = mark_overdue()
    if changed:
        logger.info("Marked %s assignments overdue", changed)
    return changed


@shared_task(name="assignments.expire_stale")
def expire_stale_assignments() -> int:
    changed = expire_stale()
    if changed:
        logger.info("Expired %s assignments", changed)
    return changed
