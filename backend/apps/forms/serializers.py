"""Form template and version serializers."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.forms.models import FormTemplate, FormVersion
from apps.forms.schema import validate_schema


class FormVersionSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = FormVersion
        fields = ("id", "version", "status", "summary", "published_at", "created_at")


class FormVersionSerializer(serializers.ModelSerializer):
    published_by_name = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    template_name = serializers.CharField(source="template.name", read_only=True)
    is_editable = serializers.BooleanField(read_only=True)

    class Meta:
        model = FormVersion
        fields = (
            "id",
            "template",
            "template_name",
            "version",
            "status",
            "schema",
            "summary",
            "change_note",
            "is_editable",
            "published_at",
            "published_by_name",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_published_by_name(self, version: FormVersion) -> str | None:
        return version.published_by.full_name if version.published_by else None

    def get_created_by_name(self, version: FormVersion) -> str | None:
        return version.created_by.full_name if version.created_by else None


class FormTemplateSerializer(serializers.ModelSerializer):
    current_version = serializers.SerializerMethodField()
    draft_version = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    assignment_count = serializers.IntegerField(read_only=True, default=0)
    version_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = FormTemplate
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "category",
            "status",
            "current_version",
            "draft_version",
            "assignment_count",
            "version_count",
            "created_by_name",
            "created_at",
            "updated_at",
            "archived_at",
        )
        read_only_fields = ("id", "slug", "status", "created_at", "updated_at", "archived_at")

    def get_created_by_name(self, template: FormTemplate) -> str | None:
        return template.created_by.full_name if template.created_by else None

    def _versions(self, template: FormTemplate):
        """Use the prefetched list when the view provided one, to avoid N+1 queries."""
        prefetched = getattr(template, "prefetched_versions", None)
        return prefetched if prefetched is not None else list(template.versions.all())

    @extend_schema_field(FormVersionSummarySerializer(allow_null=True))
    def get_current_version(self, template: FormTemplate):
        published = [
            version for version in self._versions(template) if version.status == "PUBLISHED"
        ]
        latest = max(published, key=lambda version: version.version, default=None)
        return FormVersionSummarySerializer(latest).data if latest else None

    @extend_schema_field(FormVersionSummarySerializer(allow_null=True))
    def get_draft_version(self, template: FormTemplate):
        drafts = [version for version in self._versions(template) if version.status == "DRAFT"]
        latest = max(drafts, key=lambda version: version.version, default=None)
        return FormVersionSummarySerializer(latest).data if latest else None


class FormTemplateCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=180)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    category = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    schema = serializers.JSONField(required=False)

    def validate_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("A form name is required.")
        return value.strip()

    def validate_schema(self, value):
        return validate_schema(value)


class FormTemplateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FormTemplate
        fields = ("name", "description", "category")


class SchemaUpdateSerializer(serializers.Serializer):
    """Saving the builder canvas. The schema is validated before it is stored."""

    schema = serializers.JSONField()
    change_note = serializers.CharField(
        max_length=300, required=False, allow_blank=True, default=""
    )


class DraftVersionCreateSerializer(serializers.Serializer):
    copy_from_version_id = serializers.UUIDField(required=False, allow_null=True)


class DuplicateFormSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=180, required=False, allow_blank=True)
