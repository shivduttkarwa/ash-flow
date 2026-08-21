"""Recurring schedule endpoints."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import FormValidationError
from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import roles
from apps.forms.models import FormTemplate
from apps.organizations.constants import CLINICAL_OPS_ROLES, MembershipRole
from apps.patients.models import Patient
from apps.schedules.models import FormSchedule
from apps.schedules.serializers import FormScheduleSerializer, FormScheduleWriteSerializer
from apps.schedules.services import run_schedule


@extend_schema_view(
    list=extend_schema(tags=["schedules"]),
    retrieve=extend_schema(tags=["schedules"]),
    create=extend_schema(tags=["schedules"]),
    partial_update=extend_schema(tags=["schedules"]),
    destroy=extend_schema(tags=["schedules"]),
)
class FormScheduleViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    permission_classes = [roles(*CLINICAL_OPS_ROLES, read_only=(MembershipRole.REVIEWER,))]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["is_active", "frequency", "form_template"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]
    queryset = FormSchedule.objects.all()

    def get_serializer_class(self):
        if self.action in {"create", "partial_update"}:
            return FormScheduleWriteSerializer
        return FormScheduleSerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("form_template", "pinned_version", "created_by", "organization")
            .prefetch_related("patients")
        )

    def _validate_relations(self, data: dict) -> None:
        template = data.get("form_template")
        if template is not None and template.organization_id != self.organization.id:
            raise FormValidationError(
                "That form is not available.", fields={"form_template": ["Not found."]}
            )
        pinned = data.get("pinned_version")
        if pinned is not None and pinned.organization_id != self.organization.id:
            raise FormValidationError(
                "That version is not available.", fields={"pinned_version": ["Not found."]}
            )

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = FormScheduleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        patient_ids = data.pop("patient_ids", [])
        self._validate_relations(data)

        schedule = FormSchedule.objects.create(
            organization=self.organization, created_by=request.user, **data
        )
        self._set_patients(schedule, patient_ids)
        record_audit(
            action=AuditAction.SCHEDULE_CREATED,
            organization=self.organization,
            request=request,
            actor_user=request.user,
            resource=schedule,
            metadata={"frequency": schedule.frequency, "form_id": str(schedule.form_template_id)},
        )
        return Response(FormScheduleSerializer(schedule).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args, **kwargs) -> Response:
        schedule = self.get_object()
        serializer = FormScheduleWriteSerializer(schedule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        patient_ids = data.pop("patient_ids", None)
        self._validate_relations(data)

        for key, value in data.items():
            setattr(schedule, key, value)
        schedule.save()
        if patient_ids is not None:
            self._set_patients(schedule, patient_ids)

        record_audit(
            action=AuditAction.SCHEDULE_UPDATED,
            organization=self.organization,
            request=request,
            actor_user=request.user,
            resource=schedule,
            metadata={"fields": sorted(data.keys())},
        )
        return Response(FormScheduleSerializer(schedule).data)

    def _set_patients(self, schedule: FormSchedule, patient_ids) -> None:
        patients = Patient.objects.filter(id__in=patient_ids or [], organization=self.organization)
        schedule.patients.set(patients)

    @extend_schema(tags=["schedules"], request=None, responses={200: dict})
    @action(detail=True, methods=["post"], url_path="run-now")
    def run_now(self, request: Request, pk=None) -> Response:
        """Materialise any occurrences that are due right now. Safe to call repeatedly."""
        schedule = self.get_object()
        result = run_schedule(schedule, request=request)
        return Response({**result, "schedule": FormScheduleSerializer(schedule).data})

    @extend_schema(tags=["schedules"], responses={200: dict})
    @action(detail=False, methods=["get"], url_path="form-options")
    def form_options(self, request: Request) -> Response:
        """Published forms and their versions, for the schedule editor."""
        templates = (
            FormTemplate.objects.filter(organization=self.organization, status="PUBLISHED")
            .prefetch_related("versions")
            .order_by("name")
        )
        return Response(
            [
                {
                    "id": str(template.id),
                    "name": template.name,
                    "versions": [
                        {"id": str(version.id), "version": version.version}
                        for version in sorted(
                            (
                                version
                                for version in template.versions.all()
                                if version.status == "PUBLISHED"
                            ),
                            key=lambda item: item.version,
                            reverse=True,
                        )
                    ],
                }
                for template in templates
            ]
        )
