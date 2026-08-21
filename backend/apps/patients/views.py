"""Staff-facing patient endpoints."""

from __future__ import annotations

from django.db.models import Count, Max, Min, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.assignments.constants import OPEN_ASSIGNMENT_STATUSES
from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import roles
from apps.organizations.constants import CLINICAL_OPS_ROLES, MembershipRole
from apps.patients.constants import PatientStatus
from apps.patients.models import Patient, PatientAccess, PatientNote
from apps.patients.serializers import (
    PatientAccessCreateSerializer,
    PatientAccessSerializer,
    PatientCreateSerializer,
    PatientListSerializer,
    PatientNoteSerializer,
    PatientSerializer,
)
from apps.patients.services import (
    archive_patient,
    build_access_url,
    create_access,
    create_patient,
    restore_patient,
    revoke_access,
)


@extend_schema_view(
    list=extend_schema(tags=["patients"]),
    retrieve=extend_schema(tags=["patients"]),
    create=extend_schema(tags=["patients"]),
    partial_update=extend_schema(tags=["patients"]),
)
class PatientViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    permission_classes = [roles(*CLINICAL_OPS_ROLES, read_only=(MembershipRole.REVIEWER,))]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["status", "gender"]
    ordering_fields = ["last_name", "created_at", "patient_number"]
    ordering = ["last_name", "first_name"]
    queryset = Patient.objects.all()

    def get_serializer_class(self):
        if self.action == "list":
            return PatientListSerializer
        if self.action == "create":
            return PatientCreateSerializer
        return PatientSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list":
            now = timezone.now()
            queryset = queryset.annotate(
                open_assignment_count=Count(
                    "assignments",
                    filter=Q(assignments__status__in=OPEN_ASSIGNMENT_STATUSES),
                    distinct=True,
                ),
                last_submission_at=Max("submissions__submitted_at"),
                next_due_at=Min(
                    "assignments__due_at",
                    filter=Q(
                        assignments__status__in=OPEN_ASSIGNMENT_STATUSES,
                        assignments__due_at__gte=now,
                    ),
                ),
                usable_access_count=Count(
                    "access_grants",
                    filter=Q(
                        access_grants__revoked_at__isnull=True, access_grants__expires_at__gt=now
                    ),
                    distinct=True,
                ),
            )
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.search(search)
        include_archived = self.request.query_params.get("include_archived") == "true"
        if not include_archived and not self.request.query_params.get("status"):
            queryset = queryset.exclude(status=PatientStatus.ARCHIVED)
        return queryset

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = PatientCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        patient = create_patient(
            organization=self.organization,
            data=serializer.validated_data,
            created_by=request.user,
            request=request,
        )
        return Response(PatientSerializer(patient).data, status=status.HTTP_201_CREATED)

    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        patient = self.get_object()
        record_audit(
            action=AuditAction.PATIENT_RECORD_VIEWED,
            organization=self.organization,
            request=request,
            actor_user=request.user,
            resource=patient,
        )
        return Response(PatientSerializer(patient).data)

    def perform_update(self, serializer) -> None:
        patient = serializer.save()
        record_audit(
            action=AuditAction.PATIENT_UPDATED,
            organization=self.organization,
            request=self.request,
            actor_user=self.request.user,
            resource=patient,
            metadata={"fields": sorted(serializer.validated_data.keys())},
        )

    @extend_schema(tags=["patients"], request=None, responses={200: PatientSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk=None) -> Response:
        patient = archive_patient(patient=self.get_object(), user=request.user, request=request)
        return Response(PatientSerializer(patient).data)

    @extend_schema(tags=["patients"], request=None, responses={200: PatientSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk=None) -> Response:
        patient = restore_patient(patient=self.get_object(), user=request.user, request=request)
        return Response(PatientSerializer(patient).data)

    @extend_schema(tags=["patients"], responses={200: PatientAccessSerializer(many=True)})
    @action(detail=True, methods=["get"], url_path="access")
    def list_access(self, request: Request, pk=None) -> Response:
        patient = self.get_object()
        grants = PatientAccess.objects.filter(patient=patient).select_related("created_by")
        return Response(PatientAccessSerializer(grants, many=True).data)

    @extend_schema(tags=["patients"], request=PatientAccessCreateSerializer, responses={201: dict})
    @action(detail=True, methods=["post"], url_path="access/create")
    def create_access(self, request: Request, pk=None) -> Response:
        patient = self.get_object()
        serializer = PatientAccessCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access, raw_token = create_access(
            patient=patient,
            created_by=request.user,
            channel=serializer.validated_data.get("delivery_channel"),
            label=serializer.validated_data["label"],
            ttl_days=serializer.validated_data.get("ttl_days"),
            send_invitation=serializer.validated_data["send_invitation"],
            request=request,
        )
        return Response(
            {
                "access": PatientAccessSerializer(access).data,
                # Shown once. The raw token is never stored and cannot be retrieved again.
                "access_url": build_access_url(raw_token),
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(tags=["patients"], request=None, responses={200: PatientAccessSerializer})
    @action(detail=True, methods=["post"], url_path=r"access/(?P<access_id>[0-9a-f-]+)/revoke")
    def revoke_access(self, request: Request, pk=None, access_id=None) -> Response:
        patient = self.get_object()
        access = PatientAccess.objects.filter(id=access_id, patient=patient).first()
        if access is None:
            return Response(
                {
                    "error": {
                        "code": "NOT_FOUND",
                        "message": "That access grant was not found.",
                        "fields": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        revoke_access(access=access, user=request.user, request=request)
        return Response(PatientAccessSerializer(access).data)

    @extend_schema(tags=["patients"], responses={200: PatientNoteSerializer(many=True)})
    @action(detail=True, methods=["get", "post"], url_path="notes")
    def notes(self, request: Request, pk=None) -> Response:
        patient = self.get_object()
        if request.method == "POST":
            serializer = PatientNoteSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            note = PatientNote.objects.create(
                organization=self.organization,
                patient=patient,
                author=request.user,
                body=serializer.validated_data["body"],
            )
            return Response(PatientNoteSerializer(note).data, status=status.HTTP_201_CREATED)
        queryset = PatientNote.objects.filter(patient=patient).select_related("author")
        return Response(PatientNoteSerializer(queryset, many=True).data)

    @extend_schema(tags=["patients"], responses={200: dict})
    @action(detail=True, methods=["get"])
    def timeline(self, request: Request, pk=None) -> Response:
        """Assignments and submissions for one patient, newest first."""
        from apps.assignments.models import FormAssignment
        from apps.assignments.serializers import AssignmentListSerializer
        from apps.submissions.models import Submission
        from apps.submissions.serializers import SubmissionListSerializer

        patient = self.get_object()
        assignments = (
            FormAssignment.objects.filter(patient=patient)
            .with_related()
            .order_by("-assigned_at")[:100]
        )
        submissions = (
            Submission.objects.filter(patient=patient)
            .with_related()
            .order_by("-submitted_at")[:100]
        )
        form_id = request.query_params.get("form")
        if form_id:
            assignments = [a for a in assignments if str(a.form_template_id) == form_id]
            submissions = [s for s in submissions if str(s.form_version.template_id) == form_id]
        return Response(
            {
                "assignments": AssignmentListSerializer(assignments, many=True).data,
                "submissions": SubmissionListSerializer(submissions, many=True).data,
            }
        )
