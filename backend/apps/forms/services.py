"""Form lifecycle operations.

Every state change to a template or version goes through this module so the versioning
rules (one editable draft, published versions frozen, version numbers monotonic) hold no
matter which endpoint is calling.
"""

from __future__ import annotations

import copy
from typing import Any

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ConflictError, FormValidationError
from apps.common.utils import unique_slug
from apps.forms.constants import FormStatus, FormVersionStatus
from apps.forms.models import FormTemplate, FormVersion
from apps.forms.schema import blank_schema, schema_summary, validate_schema


@transaction.atomic
def create_template(
    *,
    organization,
    name: str,
    description: str = "",
    category: str = "",
    created_by=None,
    schema: dict[str, Any] | None = None,
    request=None,
) -> FormTemplate:
    """Create a template together with its first (draft) version."""
    template = FormTemplate.objects.create(
        organization=organization,
        name=name.strip(),
        slug=unique_slug(FormTemplate, name, organization=organization),
        description=description.strip(),
        category=category.strip(),
        status=FormStatus.DRAFT,
        created_by=created_by,
    )
    definition = validate_schema(schema or blank_schema())
    version = FormVersion.objects.create(
        organization=organization,
        template=template,
        version=1,
        status=FormVersionStatus.DRAFT,
        schema=definition,
        summary=schema_summary(definition),
        created_by=created_by,
    )
    record_audit(
        action=AuditAction.FORM_CREATED,
        organization=organization,
        request=request,
        actor_user=created_by,
        resource=template,
        metadata={"name": template.name, "version_id": str(version.id)},
    )
    return template


@transaction.atomic
def save_draft_schema(
    *, version: FormVersion, schema: dict[str, Any], change_note: str = "", request=None, user=None
) -> FormVersion:
    """Replace the schema of a draft version. Published versions are rejected."""
    if not version.is_editable:
        raise ConflictError(
            "This version has been published and can no longer be edited. "
            "Create a new version instead."
        )
    definition = validate_schema(schema)
    version.schema = definition
    version.summary = schema_summary(definition)
    if change_note:
        version.change_note = change_note[:300]
    version.save(update_fields=["schema", "summary", "change_note", "updated_at"])
    record_audit(
        action=AuditAction.FORM_VERSION_UPDATED,
        organization=version.organization,
        request=request,
        actor_user=user,
        resource=version,
        metadata={"template_id": str(version.template_id), "version": version.version},
    )
    return version


@transaction.atomic
def publish_version(*, version: FormVersion, published_by=None, request=None) -> FormVersion:
    """Freeze a draft version and make it assignable."""
    if version.status == FormVersionStatus.PUBLISHED:
        raise ConflictError("This version is already published.")
    if version.status == FormVersionStatus.ARCHIVED:
        raise ConflictError("An archived version cannot be published.")

    definition = validate_schema(version.schema, require_fields=True)
    version.schema = definition
    version.summary = schema_summary(definition)
    version.status = FormVersionStatus.PUBLISHED
    version.published_at = timezone.now()
    version.published_by = published_by
    version.save(
        update_fields=[
            "schema",
            "summary",
            "status",
            "published_at",
            "published_by",
            "updated_at",
        ]
    )

    template = version.template
    if template.status != FormStatus.PUBLISHED:
        template.status = FormStatus.PUBLISHED
        template.save(update_fields=["status", "updated_at"])

    record_audit(
        action=AuditAction.FORM_VERSION_PUBLISHED,
        organization=version.organization,
        request=request,
        actor_user=published_by,
        resource=version,
        metadata={
            "template_id": str(template.id),
            "version": version.version,
            **version.summary,
        },
    )
    return version


@transaction.atomic
def create_draft_version(
    *, template: FormTemplate, created_by=None, request=None, copy_from: FormVersion | None = None
) -> FormVersion:
    """Open a new editable draft, seeded from the latest published version by default."""
    existing = template.draft_version
    if existing is not None:
        raise ConflictError(
            "This form already has an open draft. Continue editing it or publish it first."
        )

    source = copy_from or template.current_version
    if source is not None and source.template_id != template.id:
        raise ConflictError("That version belongs to a different form.")

    schema = copy.deepcopy(source.schema) if source else blank_schema()
    next_version = (template.versions.aggregate(Max("version"))["version__max"] or 0) + 1

    version = FormVersion.objects.create(
        organization=template.organization,
        template=template,
        version=next_version,
        status=FormVersionStatus.DRAFT,
        schema=schema,
        summary=schema_summary(schema),
        created_by=created_by,
    )
    record_audit(
        action=AuditAction.FORM_VERSION_CREATED,
        organization=template.organization,
        request=request,
        actor_user=created_by,
        resource=version,
        metadata={
            "template_id": str(template.id),
            "version": version.version,
            "copied_from": str(source.id) if source else None,
        },
    )
    return version


@transaction.atomic
def duplicate_template(
    *, template: FormTemplate, created_by=None, name: str | None = None, request=None
) -> FormTemplate:
    """Copy a form and its latest definition into a brand new draft template."""
    source = template.current_version or template.draft_version
    schema = copy.deepcopy(source.schema) if source else blank_schema()
    return create_template(
        organization=template.organization,
        name=(name or f"{template.name} (copy)")[:180],
        description=template.description,
        category=template.category,
        created_by=created_by,
        schema=schema,
        request=request,
    )


@transaction.atomic
def archive_template(*, template: FormTemplate, user=None, request=None) -> FormTemplate:
    from apps.assignments.constants import OPEN_ASSIGNMENT_STATUSES
    from apps.assignments.models import FormAssignment

    open_assignments = FormAssignment.objects.filter(
        form_version__template=template, status__in=OPEN_ASSIGNMENT_STATUSES
    ).count()
    if open_assignments:
        raise ConflictError(
            f"{open_assignments} assignment(s) for this form are still open. "
            "Cancel them before archiving."
        )
    template.archive()
    template.versions.filter(status=FormVersionStatus.DRAFT).update(
        status=FormVersionStatus.ARCHIVED
    )
    record_audit(
        action=AuditAction.FORM_ARCHIVED,
        organization=template.organization,
        request=request,
        actor_user=user,
        resource=template,
    )
    return template


def assert_assignable(version: FormVersion) -> None:
    """A version may only be assigned when it is published and its form is not archived."""
    if version.status != FormVersionStatus.PUBLISHED:
        raise FormValidationError(
            "Only a published version can be assigned to patients.",
            fields={"form_version": ["This version is not published."]},
        )
    if version.template.status == FormStatus.ARCHIVED:
        raise FormValidationError(
            "This form has been archived.",
            fields={"form_version": ["The form is archived."]},
        )
