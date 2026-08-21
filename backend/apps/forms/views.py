"""Form builder and versioning endpoints."""

from __future__ import annotations

from django.db.models import Count, Prefetch
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ConflictError
from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import IsOrganizationMember, roles
from apps.forms.constants import FormStatus, FormVersionStatus
from apps.forms.fields import describe_registry
from apps.forms.models import FormTemplate, FormVersion
from apps.forms.serializers import (
    DraftVersionCreateSerializer,
    DuplicateFormSerializer,
    FormTemplateCreateSerializer,
    FormTemplateSerializer,
    FormTemplateUpdateSerializer,
    FormVersionSerializer,
    FormVersionSummarySerializer,
    SchemaUpdateSerializer,
)
from apps.forms.services import (
    archive_template,
    create_draft_version,
    create_template,
    duplicate_template,
    publish_version,
    save_draft_schema,
)
from apps.organizations.constants import CLINICAL_OPS_ROLES, FORM_PUBLISH_ROLES, MembershipRole


@extend_schema(tags=["forms"], auth=[], responses={200: dict})
class FieldTypeRegistryView(APIView):
    """The field palette the builder renders, generated from the backend registry."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        from apps.forms.conditions import OPERATOR_NAMES, OPERATORS_WITHOUT_VALUE

        return Response(
            {
                "field_types": describe_registry(),
                "operators": list(OPERATOR_NAMES),
                "operators_without_value": list(OPERATORS_WITHOUT_VALUE),
            }
        )


@extend_schema_view(
    list=extend_schema(tags=["forms"]),
    retrieve=extend_schema(tags=["forms"]),
    create=extend_schema(tags=["forms"]),
    partial_update=extend_schema(tags=["forms"]),
)
class FormTemplateViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    serializer_class = FormTemplateSerializer
    permission_classes = [roles(*CLINICAL_OPS_ROLES, read_only=(MembershipRole.REVIEWER,))]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["status", "category"]
    ordering_fields = ["name", "created_at", "updated_at"]
    ordering = ["name"]
    queryset = FormTemplate.objects.all()

    def get_queryset(self):
        queryset = (
            super()
            .get_queryset()
            .select_related("created_by")
            .annotate(
                assignment_count=Count("assignments", distinct=True),
                version_count=Count("versions", distinct=True),
            )
            .prefetch_related(
                Prefetch(
                    "versions",
                    queryset=FormVersion.objects.order_by("-version"),
                    to_attr="prefetched_versions",
                )
            )
        )
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(name__icontains=search)
        if self.request.query_params.get("include_archived") != "true":
            queryset = queryset.exclude(status=FormStatus.ARCHIVED)
        return queryset

    def get_serializer_class(self):
        if self.action == "partial_update":
            return FormTemplateUpdateSerializer
        return FormTemplateSerializer

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = FormTemplateCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        template = create_template(
            organization=self.organization,
            created_by=request.user,
            request=request,
            **serializer.validated_data,
        )
        return Response(FormTemplateSerializer(template).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args, **kwargs) -> Response:
        template = self.get_object()
        serializer = FormTemplateUpdateSerializer(template, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(FormTemplateSerializer(template).data)

    @extend_schema(tags=["forms"], responses={200: FormVersionSummarySerializer(many=True)})
    @action(detail=True, methods=["get", "post"], url_path="versions")
    def versions(self, request: Request, pk=None) -> Response:
        template = self.get_object()
        if request.method == "POST":
            serializer = DraftVersionCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            copy_from = None
            copy_id = serializer.validated_data.get("copy_from_version_id")
            if copy_id:
                copy_from = FormVersion.objects.filter(
                    id=copy_id, template=template, organization=self.organization
                ).first()
                if copy_from is None:
                    raise ConflictError("That version is not part of this form.")
            version = create_draft_version(
                template=template,
                created_by=request.user,
                copy_from=copy_from,
                request=request,
            )
            return Response(FormVersionSerializer(version).data, status=status.HTTP_201_CREATED)

        versions = template.versions.select_related("published_by", "created_by").order_by(
            "-version"
        )
        return Response(FormVersionSerializer(versions, many=True).data)

    @extend_schema(tags=["forms"], request=None, responses={200: FormVersionSerializer})
    @action(detail=True, methods=["post"])
    def publish(self, request: Request, pk=None) -> Response:
        """Publish the open draft for this form."""
        template = self.get_object()
        if self.membership.role not in FORM_PUBLISH_ROLES:
            return Response(
                {
                    "error": {
                        "code": "PERMISSION_DENIED",
                        "message": "Only an owner or admin can publish a form.",
                        "fields": {},
                    }
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        draft = template.draft_version
        if draft is None:
            raise ConflictError("There is no draft to publish for this form.")
        version = publish_version(version=draft, published_by=request.user, request=request)
        return Response(FormVersionSerializer(version).data)

    @extend_schema(
        tags=["forms"], request=DuplicateFormSerializer, responses={201: FormTemplateSerializer}
    )
    @action(detail=True, methods=["post"])
    def duplicate(self, request: Request, pk=None) -> Response:
        serializer = DuplicateFormSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        copy = duplicate_template(
            template=self.get_object(),
            created_by=request.user,
            name=serializer.validated_data.get("name") or None,
            request=request,
        )
        return Response(FormTemplateSerializer(copy).data, status=status.HTTP_201_CREATED)

    @extend_schema(tags=["forms"], request=None, responses={200: FormTemplateSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk=None) -> Response:
        if self.membership.role not in FORM_PUBLISH_ROLES:
            return Response(
                {
                    "error": {
                        "code": "PERMISSION_DENIED",
                        "message": "Only an owner or admin can archive a form.",
                        "fields": {},
                    }
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        template = archive_template(template=self.get_object(), user=request.user, request=request)
        return Response(FormTemplateSerializer(template).data)


@extend_schema_view(
    list=extend_schema(tags=["forms"]),
    retrieve=extend_schema(tags=["forms"]),
)
class FormVersionViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Read a version, edit a draft's schema, or publish it."""

    serializer_class = FormVersionSerializer
    permission_classes = [roles(*CLINICAL_OPS_ROLES, read_only=(MembershipRole.REVIEWER,))]
    queryset = FormVersion.objects.all()
    filterset_fields = ["status", "template"]
    ordering = ["-version"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("template", "published_by", "created_by")
            .order_by("-version")
        )

    @extend_schema(
        tags=["forms"], request=SchemaUpdateSerializer, responses={200: FormVersionSerializer}
    )
    @action(detail=True, methods=["put"], url_path="schema")
    def update_schema(self, request: Request, pk=None) -> Response:
        version = self.get_object()
        serializer = SchemaUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version = save_draft_schema(
            version=version,
            schema=serializer.validated_data["schema"],
            change_note=serializer.validated_data["change_note"],
            user=request.user,
            request=request,
        )
        return Response(FormVersionSerializer(version).data)

    @extend_schema(tags=["forms"], request=None, responses={200: FormVersionSerializer})
    @action(detail=True, methods=["post"])
    def publish(self, request: Request, pk=None) -> Response:
        if self.membership.role not in FORM_PUBLISH_ROLES:
            return Response(
                {
                    "error": {
                        "code": "PERMISSION_DENIED",
                        "message": "Only an owner or admin can publish a form.",
                        "fields": {},
                    }
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        version = publish_version(
            version=self.get_object(), published_by=request.user, request=request
        )
        return Response(FormVersionSerializer(version).data)


@extend_schema(tags=["forms"], responses={200: FormVersionSummarySerializer(many=True)})
class AssignableFormsView(APIView):
    """Published versions available to assign, used by the assignment dialog."""

    permission_classes = [IsOrganizationMember]

    def get(self, request: Request) -> Response:
        from apps.common.permissions import resolve_membership

        membership = resolve_membership(request)
        versions = (
            FormVersion.objects.filter(
                organization=membership.organization,
                status=FormVersionStatus.PUBLISHED,
                template__status=FormStatus.PUBLISHED,
            )
            .select_related("template")
            .order_by("template__name", "-version")
        )
        latest: dict[str, FormVersion] = {}
        for version in versions:
            latest.setdefault(str(version.template_id), version)
        return Response(
            [
                {
                    "form_template_id": str(version.template_id),
                    "form_name": version.template.name,
                    "form_version_id": str(version.id),
                    "version": version.version,
                    "summary": version.summary,
                }
                for version in latest.values()
            ]
        )
