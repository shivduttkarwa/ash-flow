"""Assignment serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.assignments.constants import AssignmentPriority
from apps.assignments.models import FormAssignment


class AssignmentListSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    patient_number = serializers.CharField(source="patient.patient_number", read_only=True)
    form_name = serializers.CharField(source="form_template.name", read_only=True)
    form_version_number = serializers.IntegerField(source="form_version.version", read_only=True)
    assigned_by_name = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)
    schedule_name = serializers.CharField(source="schedule.name", read_only=True, default=None)

    class Meta:
        model = FormAssignment
        fields = (
            "id",
            "patient",
            "patient_name",
            "patient_number",
            "form_template",
            "form_name",
            "form_version",
            "form_version_number",
            "status",
            "priority",
            "assigned_at",
            "due_at",
            "expires_at",
            "submitted_at",
            "completed_at",
            "is_overdue",
            "assigned_by_name",
            "schedule",
            "schedule_name",
            "reopen_count",
        )

    def get_patient_name(self, assignment: FormAssignment) -> str:
        return assignment.patient.full_name

    def get_assigned_by_name(self, assignment: FormAssignment) -> str:
        return assignment.assigned_by.full_name if assignment.assigned_by else "Schedule"


class AssignmentDetailSerializer(AssignmentListSerializer):
    instructions = serializers.CharField(read_only=True)
    cancellation_reason = serializers.CharField(read_only=True)
    form_schema = serializers.SerializerMethodField()
    has_draft = serializers.SerializerMethodField()
    current_submission_id = serializers.SerializerMethodField()

    class Meta(AssignmentListSerializer.Meta):
        fields = (
            *AssignmentListSerializer.Meta.fields,
            "instructions",
            "cancellation_reason",
            "started_at",
            "cancelled_at",
            "form_schema",
            "has_draft",
            "current_submission_id",
            "created_at",
            "updated_at",
        )

    def get_form_schema(self, assignment: FormAssignment) -> dict:
        return assignment.form_version.schema

    def get_has_draft(self, assignment: FormAssignment) -> bool:
        return hasattr(assignment, "draft")

    def get_current_submission_id(self, assignment: FormAssignment) -> str | None:
        submission = assignment.submissions.filter(is_current=True).only("id").first()
        return str(submission.id) if submission else None


class AssignmentCreateSerializer(serializers.Serializer):
    patient_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=500
    )
    form_version_id = serializers.UUIDField()
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    priority = serializers.ChoiceField(
        choices=AssignmentPriority.choices, default=AssignmentPriority.NORMAL
    )
    instructions = serializers.CharField(required=False, allow_blank=True, default="")
    allow_duplicate = serializers.BooleanField(default=False)
    send_notification = serializers.BooleanField(default=True)


class AssignmentUpdateSerializer(serializers.Serializer):
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=AssignmentPriority.choices, required=False)
    instructions = serializers.CharField(required=False, allow_blank=True)


class AssignmentCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class PatientAssignmentSerializer(serializers.ModelSerializer):
    """The patient's own view of an assignment. Deliberately narrower than the staff view."""

    form_name = serializers.CharField(source="form_template.name", read_only=True)
    form_description = serializers.CharField(source="form_template.description", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = FormAssignment
        fields = (
            "id",
            "form_name",
            "form_description",
            "status",
            "priority",
            "instructions",
            "assigned_at",
            "due_at",
            "expires_at",
            "submitted_at",
            "is_overdue",
        )
        read_only_fields = fields
