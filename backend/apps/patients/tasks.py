"""Patient access housekeeping."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.patients.models import AccessChallenge

logger = logging.getLogger("ashflow.patients")


@shared_task(name="patients.purge_expired_access")
def purge_expired_access() -> int:
    """Delete spent one-time codes. Access grants are kept for the audit trail."""
    cutoff = timezone.now() - timedelta(days=2)
    deleted, _ = AccessChallenge.objects.filter(created_at__lt=cutoff).delete()
    if deleted:
        logger.info("Purged %s expired access challenges", deleted)
    return deleted
