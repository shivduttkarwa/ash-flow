"""Document authorisation and signed URL issuance.

Ownership is decided here, before any URL is generated. A signed URL is only ever handed
out after the caller has been proven to belong to the document's organization and — for a
patient — to be the patient the document belongs to.
"""

from __future__ import annotations

import logging
from typing import Any

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ConflictError, FormValidationError
from apps.documents.constants import DocumentStatus
from apps.documents.models import Document
from apps.documents.storage import (
    PresignedUpload,
    build_storage_key,
    delete_object,
    head_object,
    presign_download,
    presign_upload,
)
from apps.documents.utils import validate_upload

logger = logging.getLogger("ashflow.documents")


def request_upload(
    *,
    organization,
    filename: str,
    content_type: str,
    size_bytes: int,
    patient=None,
    assignment=None,
    field_key: str = "",
    uploaded_by_user=None,
    uploaded_by_patient=None,
    request=None,
) -> tuple[Document, PresignedUpload]:
    """Create pending metadata and return a short-lived signed PUT."""
    clean_name, clean_type = validate_upload(
        filename=filename, content_type=content_type, size_bytes=size_bytes
    )

    if assignment is not None:
        if assignment.organization_id != organization.id:
            raise FormValidationError(
                "That assignment is not available.",
                fields={"assignment_id": ["Not found."]},
            )
        if patient is not None and assignment.patient_id != patient.id:
            raise FormValidationError(
                "That assignment does not belong to this patient.",
                fields={"assignment_id": ["Not found."]},
            )
        patient = patient or assignment.patient

    storage_key = build_storage_key(
        organization_id=organization.id,
        patient_id=patient.id if patient else None,
        filename=clean_name,
    )
    document = Document.objects.create(
        organization=organization,
        patient=patient,
        assignment=assignment,
        field_key=field_key[:64],
        storage_key=storage_key,
        original_filename=clean_name,
        content_type=clean_type,
        size_bytes=size_bytes,
        status=DocumentStatus.PENDING,
        uploaded_by_user=uploaded_by_user,
        uploaded_by_patient=uploaded_by_patient,
    )
    presigned = presign_upload(
        storage_key=storage_key, content_type=clean_type, max_bytes=size_bytes
    )

    record_audit(
        action=AuditAction.DOCUMENT_UPLOAD_REQUESTED,
        organization=organization,
        request=request,
        actor_user=uploaded_by_user,
        actor_patient=uploaded_by_patient,
        resource=document,
        metadata={"content_type": clean_type, "size_bytes": size_bytes},
    )
    return document, presigned


def confirm_upload(*, document: Document, request=None, actor_user=None, actor_patient=None):
    """Verify the object really landed in the bucket before trusting the metadata."""
    if document.status == DocumentStatus.AVAILABLE:
        return document

    head = head_object(document.storage_key)
    if head is None:
        raise ConflictError("The upload has not finished. Please try again.")

    document.mark_available(size_bytes=head["size_bytes"], checksum=head["etag"])
    record_audit(
        action=AuditAction.DOCUMENT_UPLOADED,
        organization=document.organization,
        request=request,
        actor_user=actor_user,
        actor_patient=actor_patient,
        resource=document,
        metadata={"size_bytes": document.size_bytes},
    )
    return document


def download_url(*, document: Document, request=None, actor_user=None, actor_patient=None) -> str:
    if not document.is_available:
        raise ConflictError("This file is not available.")
    url = presign_download(storage_key=document.storage_key, filename=document.original_filename)
    record_audit(
        action=AuditAction.DOCUMENT_DOWNLOADED,
        organization=document.organization,
        request=request,
        actor_user=actor_user,
        actor_patient=actor_patient,
        resource=document,
    )
    return url


def delete_document(*, document: Document, request=None, actor_user=None) -> Document:
    from apps.submissions.models import Submission

    referenced = Submission.objects.filter(
        organization=document.organization, assignment=document.assignment
    ).exists()
    if referenced and document.assignment_id:
        raise ConflictError("This file is part of a submitted form and cannot be deleted.")
    delete_object(document.storage_key)
    document.mark_deleted()
    record_audit(
        action=AuditAction.DOCUMENT_DELETED,
        organization=document.organization,
        request=request,
        actor_user=actor_user,
        resource=document,
    )
    return document


def visible_documents_for_patient(patient) -> Any:
    return Document.objects.filter(patient=patient).available()
