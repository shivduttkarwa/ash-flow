"""Private document metadata.

File bytes live in a private S3 bucket and are only ever reached through short-lived
signed URLs. This table holds the metadata plus the ownership facts every authorisation
check depends on.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import OrganizationOwnedModel
from apps.documents.constants import DocumentStatus


class DocumentQuerySet(models.QuerySet):
    def available(self) -> DocumentQuerySet:
        return self.filter(status=DocumentStatus.AVAILABLE)


class Document(OrganizationOwnedModel):
    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="documents",
        null=True,
        blank=True,
    )
    assignment = models.ForeignKey(
        "assignments.FormAssignment",
        on_delete=models.SET_NULL,
        related_name="documents",
        null=True,
        blank=True,
    )
    field_key = models.CharField(max_length=64, blank=True)

    storage_key = models.CharField(max_length=400, unique=True)
    original_filename = models.CharField(max_length=200)
    content_type = models.CharField(max_length=120)
    size_bytes = models.PositiveBigIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True)

    status = models.CharField(
        max_length=12, choices=DocumentStatus.choices, default=DocumentStatus.PENDING
    )
    uploaded_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_documents",
    )
    uploaded_by_patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_documents",
    )
    uploaded_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = DocumentQuerySet.as_manager()

    class Meta:
        db_table = "documents_document"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"], name="document_org_status_idx"),
            models.Index(fields=["patient", "-created_at"], name="document_patient_idx"),
            models.Index(fields=["assignment"], name="document_assignment_idx"),
        ]

    def __str__(self) -> str:
        return self.original_filename

    @property
    def is_available(self) -> bool:
        return self.status == DocumentStatus.AVAILABLE

    def mark_available(self, size_bytes: int = 0, checksum: str = "") -> None:
        self.status = DocumentStatus.AVAILABLE
        self.uploaded_at = timezone.now()
        if size_bytes:
            self.size_bytes = size_bytes
        if checksum:
            self.checksum = checksum[:64]
        self.save(update_fields=["status", "uploaded_at", "size_bytes", "checksum", "updated_at"])

    def mark_deleted(self) -> None:
        self.status = DocumentStatus.DELETED
        self.deleted_at = timezone.now()
        self.save(update_fields=["status", "deleted_at", "updated_at"])
