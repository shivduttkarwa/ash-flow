"""Staff assignment endpoints."""

from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.assignments.constants import OPEN_ASSIGNMENT_STATUSES, AssignmentStatus
from apps.assignments.models import FormAssignment
from apps.assignments.serializers import (
    AssignmentCancelSerializer,
    AssignmentCreateSerializer,
    AssignmentDetailSerializer,
    AssignmentListSerializer,
    AssignmentUpdateSerializer,
)
from apps.assignments.services import bulk_assign, cancel_assignment, update_assignment
from apps.common.exceptions import FormValidationError
from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import roles
from apps.forms.models import FormVersion
from apps.forms.services import assert_assignable
from apps.organizations.constants import CLINICAL_OPS_ROLES, MembershipRole
from apps.patients.models import Patient


class AssignmentFilter(filters.FilterSet):
    status = filters.MultipleChoiceFilter(choices=AssignmentStatus.choices)
    patient = filters.UUIDFilter(field_name="patient_id")
    form = filters.UUIDFilter(field_name="form_template_id")
    schedule = filters.UUIDFilter(field_name="schedule_id")
    due_after = filters.IsoDateTimeFilter(field_name="due_at", lookup_expr="gte")
    due_before = filters.IsoDateTimeFilter(field_name="due_at", lookup_expr="lte")
    assigned_after = filters.IsoDateTimeFilter(field_name="assigned_at", lookup_expr="gte")
    assigned_before = filters.IsoDateTimeFilter(field_name="assigned_at", lookup_expr="lte")
    open_only = filters.BooleanFilter(method="filter_open")
    overdue = filters.BooleanFilter(method="filter_overdue")

    class Meta:
        model = FormAssignment
        fields = ["status", "patient", "form", "schedule", "priority"]

    def filter_open(self, queryset, name, value):
        return queryset.filter(status__in=OPEN_ASSIGNMENT_STATUSES) if value else queryset

    def filter_overdue(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            status__in=OPEN_ASSIGNMENT_STATUSES,
            due_at__isnull=False,
            due_at__lt=timezone.now(),
        )


@extend_schema_view(
    list=extend_schema(tags=["assignments"]),
    retrieve=extend_schema(tags=["assignments"]),
    create=extend_schema(tags=["assignments"]),
    partial_update=extend_schema(tags=["assignments"]),
)
class AssignmentViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    permission_classes = [roles(*CLINICAL_OPS_ROLES, read_only=(MembershipRole.REVIEWER,))]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_class = AssignmentFilter
    ordering_fields = ["due_at", "assigned_at", "status", "priority"]
    ordering = ["-assigned_at"]
    queryset = FormAssignment.objects.all()

    def get_serializer_class(self):
        return (
            AssignmentDetailSerializer if self.action in {"retrieve"} else AssignmentListSerializer
        )

    def get_queryset(self):
        queryset = super().get_queryset().with_related()
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(patient__last_name__icontains=search)
                | Q(patient__first_name__icontains=search)
                | Q(patient__patient_number__icontains=search)
                | Q(form_template__name__icontains=search)
            )
        return queryset

    @extend_schema(tags=["assignments"], request=AssignmentCreateSerializer, responses={201: dict})
    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = AssignmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        version = (
            FormVersion.objects.select_related("template")
            .filter(id=data["form_version_id"], organization=self.organization)
            .first()
        )
        if version is None:
            raise FormValidationError(
                "That form version is not available.",
                fields={"form_version_id": ["Not found."]},
            )
        assert_assignable(version)

        patients = list(
            Patient.objects.filter(id__in=data["patient_ids"], organization=self.organization)
        )
        found_ids = {str(patient.id) for patient in patients}
        missing = [str(pid) for pid in data["patient_ids"] if str(pid) not in found_ids]
        if not patients:
            raise FormValidationError(
                "None of the selected patients are available.",
                fields={"patient_ids": ["No matching patients."]},
            )

        result = bulk_assign(
            organization=self.organization,
            patients=patients,
            form_version=version,
            assigned_by=request.user,
            request=request,
            due_at=data.get("due_at"),
            expires_at=data.get("expires_at"),
            priority=data["priority"],
            instructions=data["instructions"],
            allow_duplicate=data["allow_duplicate"],
            send_notification=data["send_notification"],
        )
        skipped = result["skipped"] + [
            {"patient_id": pid, "patient_name": "", "reason": "Patient not found."}
            for pid in missing
        ]
        return Response(
            {
                "created": AssignmentListSerializer(result["created"], many=True).data,
                "created_count": len(result["created"]),
                "skipped": skipped,
                "skipped_count": len(skipped),
            },
            status=status.HTTP_201_CREATED if result["created"] else status.HTTP_207_MULTI_STATUS,
        )

    def partial_update(self, request: Request, *args, **kwargs) -> Response:
        serializer = AssignmentUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        assignment = update_assignment(
            assignment=self.get_object(),
            data=serializer.validated_data,
            user=request.user,
            request=request,
        )
        return Response(AssignmentDetailSerializer(assignment).data)

    @extend_schema(
        tags=["assignments"],
        request=AssignmentCancelSerializer,
        responses={200: AssignmentDetailSerializer},
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk=None) -> Response:
        serializer = AssignmentCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assignment = cancel_assignment(
            assignment=self.get_object(),
            user=request.user,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return Response(AssignmentDetailSerializer(assignment).data)

    @extend_schema(tags=["assignments"], request=None, responses={200: dict})
    @action(detail=True, methods=["post"], url_path="remind")
    def remind(self, request: Request, pk=None) -> Response:
        """Send an immediate reminder for one open assignment."""
        from apps.assignments.services import assignment_context
        from apps.notifications.constants import NotificationType
        from apps.notifications.services import notify

        assignment = self.get_object()
        if assignment.status not in OPEN_ASSIGNMENT_STATUSES:
            return Response(
                {
                    "error": {
                        "code": "CONFLICT",
                        "message": "Only an open assignment can be reminded.",
                        "fields": {},
                    }
                },
                status=status.HTTP_409_CONFLICT,
            )
        notify(
            organization=self.organization,
            notification_type=NotificationType.FORM_REMINDER,
            patient=assignment.patient,
            context=assignment_context(assignment),
        )
        assignment.reminder_sent_at = timezone.now()
        assignment.save(update_fields=["reminder_sent_at", "updated_at"])
        return Response({"detail": "Reminder sent."})
