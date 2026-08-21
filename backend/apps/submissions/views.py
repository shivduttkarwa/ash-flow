"""Staff submission inbox and review actions."""

from __future__ import annotations

from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import IsOrganizationMember
from apps.submissions.constants import OPEN_REVIEW_STATUSES, SubmissionStatus
from apps.submissions.models import Submission
from apps.submissions.serializers import (
    SubmissionDetailSerializer,
    SubmissionListSerializer,
    SubmissionReopenSerializer,
    SubmissionReviewSerializer,
)
from apps.submissions.services import compare, reopen, review, start_review


class SubmissionFilter(filters.FilterSet):
    status = filters.MultipleChoiceFilter(choices=SubmissionStatus.choices)
    patient = filters.UUIDFilter(field_name="patient_id")
    form = filters.UUIDFilter(field_name="form_version__template_id")
    reviewer = filters.UUIDFilter(field_name="reviewed_by_id")
    submitted_after = filters.IsoDateTimeFilter(field_name="submitted_at", lookup_expr="gte")
    submitted_before = filters.IsoDateTimeFilter(field_name="submitted_at", lookup_expr="lte")
    awaiting_review = filters.BooleanFilter(method="filter_awaiting")
    current_only = filters.BooleanFilter(field_name="is_current")

    class Meta:
        model = Submission
        fields = ["status", "patient", "form", "reviewer"]

    def filter_awaiting(self, queryset, name, value):
        return queryset.filter(status__in=OPEN_REVIEW_STATUSES) if value else queryset


@extend_schema_view(
    list=extend_schema(tags=["submissions"]),
    retrieve=extend_schema(tags=["submissions"]),
)
class SubmissionViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsOrganizationMember]
    filterset_class = SubmissionFilter
    ordering_fields = ["submitted_at", "reviewed_at", "status"]
    ordering = ["-submitted_at"]
    queryset = Submission.objects.all()

    def get_serializer_class(self):
        return SubmissionDetailSerializer if self.action == "retrieve" else SubmissionListSerializer

    def get_queryset(self):
        queryset = super().get_queryset().with_related()
        search = self.request.query_params.get("search", "").strip()
        if search:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(patient__first_name__icontains=search)
                | Q(patient__last_name__icontains=search)
                | Q(patient__patient_number__icontains=search)
                | Q(form_version__template__name__icontains=search)
            )
        return queryset

    def retrieve(self, request: Request, *args, **kwargs) -> Response:
        submission = self.get_object()
        record_audit(
            action=AuditAction.SUBMISSION_VIEWED,
            organization=self.organization,
            request=request,
            actor_user=request.user,
            resource=submission,
            metadata={"patient_id": str(submission.patient_id)},
        )
        start_review(submission=submission, user=request.user, request=request)
        return Response(SubmissionDetailSerializer(submission).data)

    @extend_schema(
        tags=["submissions"],
        request=SubmissionReviewSerializer,
        responses={200: SubmissionDetailSerializer},
    )
    @action(detail=True, methods=["post"])
    def review(self, request: Request, pk=None) -> Response:
        serializer = SubmissionReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = review(
            submission=self.get_object(),
            user=request.user,
            notes=serializer.validated_data["notes"],
            request=request,
        )
        return Response(SubmissionDetailSerializer(submission).data)

    @extend_schema(
        tags=["submissions"],
        request=SubmissionReopenSerializer,
        responses={200: SubmissionDetailSerializer},
    )
    @action(detail=True, methods=["post"])
    def reopen(self, request: Request, pk=None) -> Response:
        serializer = SubmissionReopenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = reopen(
            submission=self.get_object(),
            user=request.user,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return Response(SubmissionDetailSerializer(submission).data)

    @extend_schema(tags=["submissions"], responses={200: dict})
    @action(detail=False, methods=["get"], url_path="compare")
    def compare_submissions(self, request: Request) -> Response:
        """Side-by-side comparison of up to five submissions for the same patient."""
        ids = [value for value in request.query_params.get("ids", "").split(",") if value][:5]
        submissions = list(self.get_queryset().filter(id__in=ids).select_related("form_version"))
        if len({submission.patient_id for submission in submissions}) > 1:
            from apps.common.exceptions import FormValidationError

            raise FormValidationError(
                "Only submissions for the same patient can be compared.",
                fields={"ids": ["Mixed patients."]},
            )
        return Response(compare(submissions))
