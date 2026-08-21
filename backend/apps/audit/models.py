"""Append-only audit trail.

Rows are never updated or deleted through the application. Metadata is a small JSON blob
for context (counts, ids, status transitions) and deliberately never holds form answers or
any other clinical content.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.audit.constants import ActorType, AuditAction
from apps.common.models import UUIDPrimaryKeyModel


class AuditLog(UUIDPrimaryKeyModel):
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="audit_logs",
        null=True,
        blank=True,
    )
    actor_type = models.CharField(
        max_length=12, choices=ActorType.choices, default=ActorType.SYSTEM
    )
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor_patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor_label = models.CharField(max_length=180, blank=True)
    action = models.CharField(max_length=48, choices=AuditAction.choices, db_index=True)
    resource_type = models.CharField(max_length=48, blank=True, db_index=True)
    resource_id = models.CharField(max_length=64, blank=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"], name="audit_org_created_idx"),
            models.Index(
                fields=["organization", "action", "-created_at"], name="audit_org_action_idx"
            ),
            models.Index(fields=["resource_type", "resource_id"], name="audit_resource_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.action} {self.resource_type}:{self.resource_id}"
