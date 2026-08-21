"""Document housekeeping."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.documents.constants import PENDING_UPLOAD_TTL_HOURS, DocumentStatus
from apps.documents.models import Document
from apps.documents.storage import delete_object

logger = logging.getLogger("ashflow.documents")


@shared_task(name="documents.prune_abandoned_uploads")
def prune_abandoned_uploads() -> int:
    """Remove metadata rows for uploads the browser never completed."""
    cutoff = timezone.now() - timedelta(hours=PENDING_UPLOAD_TTL_HOURS)
    abandoned = Document.objects.filter(status=DocumentStatus.PENDING, created_at__lt=cutoff)[:500]
    removed = 0
    for document in abandoned:
        delete_object(document.storage_key)
        document.delete()
        removed += 1
    if removed:
        logger.info("Pruned %s abandoned uploads", removed)
    return removed
