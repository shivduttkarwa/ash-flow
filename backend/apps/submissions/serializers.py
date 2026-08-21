"""Submission serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.submissions.models import Submission, SubmissionDraft


class SubmissionListSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    patient_number = serializers.CharField(source="patient.patient_number", read_only=True)
    form_name = serializers.CharField(source="form_version.template.name", read_only=True)
    form_version_number = serializers.IntegerField(source="form_version.version", read_only=True)
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Submission
        fields = (
            "id",
            "patient",
            "patient_name",
            "patient_number",
            "assignment",
            "form_version",
            "form_name",
            "form_version_number",
            "revision",
            "is_current",
            "status",
            "submitted_at",
            "reviewed_at",
            "reviewed_by_name",
            "answered_field_count",
        )

    def get_patient_name(self, submission: Submission) -> str:
        return submission.patient.full_name

    def get_reviewed_by_name(self, submission: Submission) -> str | None:
        return submission.reviewed_by.full_name if submission.reviewed_by else None


class SubmissionDetailSerializer(SubmissionListSerializer):
    """Includes the exact schema the answers were captured against."""

    form_schema = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()
    submitted_by = serializers.SerializerMethodField()

    class Meta(SubmissionListSerializer.Meta):
        fields = (
            *SubmissionListSerializer.Meta.fields,
            "answers",
            "form_schema",
            "attachments",
            "review_notes",
            "reopened_at",
            "reopen_reason",
            "submitted_by",
            "created_at",
            "updated_at",
        )

    def get_form_schema(self, submission: Submission) -> dict:
        return submission.form_version.schema

    def get_submitted_by(self, submission: Submission) -> str:
        if submission.submitted_by_patient:
            return submission.patient.full_name
        return (
            submission.submitted_by_user.full_name
            if submission.submitted_by_user
            else "Clinic staff"
        )

    def get_attachments(self, submission: Submission) -> list[dict]:
        from apps.documents.models import Document

        referenced = [
            value
            for answer in submission.answers.values()
            if isinstance(answer, list)
            for value in answer
            if isinstance(value, str)
        ]
        if not referenced:
            return []
        documents = Document.objects.filter(
            id__in=[value for value in referenced if _looks_like_uuid(value)],
            organization=submission.organization,
        )
        return [
            {
                "id": str(document.id),
                "filename": document.original_filename,
                "content_type": document.content_type,
                "size_bytes": document.size_bytes,
                "field_key": document.field_key,
            }
            for document in documents
        ]


def _looks_like_uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return False
    return True


class SubmissionReviewSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True, default="", max_length=5000)


class SubmissionReopenSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=300)


class DraftSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubmissionDraft
        fields = ("answers", "current_section", "last_saved_at", "save_count")
        read_only_fields = ("last_saved_at", "save_count")


class DraftSaveSerializer(serializers.Serializer):
    answers = serializers.DictField(required=True)
    current_section = serializers.IntegerField(required=False, min_value=0, default=0)


class SubmitSerializer(serializers.Serializer):
    answers = serializers.DictField(required=True)
