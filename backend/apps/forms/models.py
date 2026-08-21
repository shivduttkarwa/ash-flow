"""Form templates and their immutable published versions."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import OrganizationOwnedModel
from apps.forms.constants import FormStatus, FormVersionStatus
from apps.forms.schema import blank_schema, schema_summary


class FormTemplateQuerySet(models.QuerySet):
    def not_archived(self) -> FormTemplateQuerySet:
        return self.exclude(status=FormStatus.ARCHIVED)

    def assignable(self) -> FormTemplateQuerySet:
        return self.filter(status=FormStatus.PUBLISHED)


class FormTemplate(OrganizationOwnedModel):
    """A named form. Content always lives in a version, never on the template."""

    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=80)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=80, blank=True)
    status = models.CharField(
        max_length=16, choices=FormStatus.choices, default=FormStatus.DRAFT, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_forms",
    )
    archived_at = models.DateTimeField(null=True, blank=True)

    objects = FormTemplateQuerySet.as_manager()

    class Meta:
        db_table = "forms_form_template"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "slug"], name="uniq_form_slug_per_org")
        ]
        indexes = [models.Index(fields=["organization", "status"], name="form_org_status_idx")]

    def __str__(self) -> str:
        return self.name

    @property
    def published_versions(self):
        return self.versions.filter(status=FormVersionStatus.PUBLISHED).order_by("-version")

    @property
    def current_version(self):
        return self.published_versions.first()

    @property
    def draft_version(self):
        return self.versions.filter(status=FormVersionStatus.DRAFT).order_by("-version").first()

    def archive(self) -> None:
        self.status = FormStatus.ARCHIVED
        self.archived_at = timezone.now()
        self.save(update_fields=["status", "archived_at", "updated_at"])


class PublishedVersionIsImmutable(RuntimeError):
    """Raised when code attempts to change a version that has already been published."""


class FormVersionQuerySet(models.QuerySet):
    def published(self) -> FormVersionQuerySet:
        return self.filter(status=FormVersionStatus.PUBLISHED)


class FormVersion(OrganizationOwnedModel):
    """One immutable snapshot of a form definition.

    Once `status` becomes PUBLISHED the schema is frozen. Historical submissions keep a
    foreign key to the exact version they were answered against, so changing a form can
    never rewrite what a patient actually saw.
    """

    template = models.ForeignKey(FormTemplate, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16,
        choices=FormVersionStatus.choices,
        default=FormVersionStatus.DRAFT,
        db_index=True,
    )
    schema = models.JSONField(default=blank_schema)
    summary = models.JSONField(default=dict, blank=True)
    change_note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_form_versions",
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="published_form_versions",
    )
    published_at = models.DateTimeField(null=True, blank=True)

    objects = FormVersionQuerySet.as_manager()

    _IMMUTABLE_FIELDS = ("schema", "version", "template_id", "organization_id")

    class Meta:
        db_table = "forms_form_version"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "version"], name="uniq_version_per_template"
            ),
            models.UniqueConstraint(
                fields=["template"],
                condition=models.Q(status=FormVersionStatus.DRAFT),
                name="one_draft_version_per_template",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "status"], name="version_org_status_idx"),
            models.Index(fields=["template", "-version"], name="version_template_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.template.name} v{self.version}"

    @property
    def is_published(self) -> bool:
        return self.status == FormVersionStatus.PUBLISHED

    @property
    def is_editable(self) -> bool:
        return self.status == FormVersionStatus.DRAFT

    @property
    def label(self) -> str:
        return f"v{self.version}"

    def refresh_summary(self) -> None:
        self.summary = schema_summary(self.schema)

    def save(self, *args, **kwargs):
        """Guard the immutability rule at the last possible moment before the database."""
        if self.pk and not self._state.adding:
            stored = (
                FormVersion.objects.filter(pk=self.pk)
                .values("status", "schema", "version", "template_id", "organization_id")
                .first()
            )
            if stored and stored["status"] == FormVersionStatus.PUBLISHED:
                update_fields = set(kwargs.get("update_fields") or [])
                changed = {
                    name for name in self._IMMUTABLE_FIELDS if getattr(self, name) != stored[name]
                }
                if changed or update_fields & {"schema", "version", "template", "organization"}:
                    raise PublishedVersionIsImmutable(
                        "A published form version cannot be modified. Create a new version."
                    )
        return super().save(*args, **kwargs)
