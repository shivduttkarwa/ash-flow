"""Schedule serializers."""

from __future__ import annotations

import zoneinfo

from rest_framework import serializers

from apps.schedules.models import FormSchedule
from apps.schedules.services import upcoming_occurrences


class FormScheduleSerializer(serializers.ModelSerializer):
    form_name = serializers.CharField(source="form_template.name", read_only=True)
    cadence = serializers.CharField(read_only=True)
    effective_timezone = serializers.CharField(read_only=True)
    patient_ids = serializers.PrimaryKeyRelatedField(source="patients", many=True, read_only=True)
    patient_count = serializers.SerializerMethodField()
    next_occurrences = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = FormSchedule
        fields = (
            "id",
            "name",
            "form_template",
            "form_name",
            "version_policy",
            "pinned_version",
            "timezone",
            "effective_timezone",
            "frequency",
            "cadence",
            "weekday",
            "day_of_month",
            "interval_days",
            "start_date",
            "end_date",
            "due_time",
            "lead_time_days",
            "expires_after_days",
            "send_reminders",
            "reminder_hours_before",
            "notify_on_assign",
            "patient_selection",
            "patient_ids",
            "patient_count",
            "instructions",
            "is_active",
            "last_run_at",
            "last_generated_count",
            "next_occurrences",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "last_run_at",
            "last_generated_count",
            "created_at",
            "updated_at",
        )

    def get_patient_count(self, schedule: FormSchedule) -> int:
        return schedule.eligible_patients().count()

    def get_next_occurrences(self, schedule: FormSchedule) -> list:
        return upcoming_occurrences(schedule, count=5)

    def get_created_by_name(self, schedule: FormSchedule) -> str | None:
        return schedule.created_by.full_name if schedule.created_by else None


class FormScheduleWriteSerializer(serializers.ModelSerializer):
    patient_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True
    )

    class Meta:
        model = FormSchedule
        fields = (
            "name",
            "form_template",
            "version_policy",
            "pinned_version",
            "timezone",
            "frequency",
            "weekday",
            "day_of_month",
            "interval_days",
            "start_date",
            "end_date",
            "due_time",
            "lead_time_days",
            "expires_after_days",
            "send_reminders",
            "reminder_hours_before",
            "notify_on_assign",
            "patient_selection",
            "patient_ids",
            "instructions",
            "is_active",
        )

    def validate_timezone(self, value: str) -> str:
        if value and value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Choose a valid timezone.")
        return value

    def validate(self, attrs: dict) -> dict:
        from apps.schedules.constants import VersionPolicy
        from apps.schedules.services import validate_schedule_rule

        merged = {**_instance_values(self.instance), **attrs}
        validate_schedule_rule(merged)

        if merged.get("version_policy") == VersionPolicy.PINNED and not merged.get(
            "pinned_version"
        ):
            raise serializers.ValidationError(
                {"pinned_version": ["Choose the version this schedule should always use."]}
            )
        if merged.get("end_date") and merged.get("start_date"):
            if merged["end_date"] < merged["start_date"]:
                raise serializers.ValidationError(
                    {"end_date": ["The end date must be on or after the start date."]}
                )
        return attrs


def _instance_values(instance) -> dict:
    if instance is None:
        return {}
    return {
        "frequency": instance.frequency,
        "weekday": instance.weekday,
        "day_of_month": instance.day_of_month,
        "interval_days": instance.interval_days,
        "start_date": instance.start_date,
        "end_date": instance.end_date,
        "version_policy": instance.version_policy,
        "pinned_version": instance.pinned_version,
    }
