"""Celery application and periodic schedule."""

from __future__ import annotations

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("ashflow")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "materialise-due-schedules": {
        "task": "schedules.materialise_due_schedules",
        "schedule": crontab(minute="*/10"),
    },
    "send-due-reminders": {
        "task": "schedules.send_due_reminders",
        "schedule": crontab(minute="*/15"),
    },
    "mark-overdue-assignments": {
        "task": "assignments.mark_overdue",
        "schedule": crontab(minute="*/15"),
    },
    "expire-stale-assignments": {
        "task": "assignments.expire_stale",
        "schedule": crontab(minute=5, hour="*/6"),
    },
    "purge-expired-patient-access": {
        "task": "patients.purge_expired_access",
        "schedule": crontab(minute=30, hour=3),
    },
    "retry-failed-notifications": {
        "task": "notifications.retry_failed",
        "schedule": crontab(minute="*/30"),
    },
    "prune-abandoned-documents": {
        "task": "documents.prune_abandoned_uploads",
        "schedule": crontab(minute=0, hour=4),
    },
}
