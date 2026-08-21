"""Organization settings and member management."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.permissions import IsOrganizationMember, resolve_membership, roles
from apps.notifications.constants import NotificationChannel, NotificationType
from apps.notifications.services import notify
from apps.organizations.constants import ORG_ADMIN_ROLES, MembershipStatus
from apps.organizations.models import Membership, Organization
from apps.organizations.serializers import (
    MembershipCreateSerializer,
    MembershipSerializer,
    MembershipUpdateSerializer,
    OrganizationSerializer,
)
from apps.organizations.services import invite_member, remove_member, update_member


@extend_schema_view(
    get=extend_schema(tags=["organizations"], responses={200: OrganizationSerializer}),
    patch=extend_schema(
        tags=["organizations"],
        request=OrganizationSerializer,
        responses={200: OrganizationSerializer, 403: dict},
    ),
)
class CurrentOrganizationView(APIView):
    """Read or update the organization the caller is signed in to."""

    permission_classes = [IsOrganizationMember]

    def get(self, request: Request) -> Response:
        membership = resolve_membership(request)
        organization = (
            Organization.objects.filter(id=membership.organization_id)
            .annotate(
                member_count=Count(
                    "memberships", filter=Q(memberships__status=MembershipStatus.ACTIVE)
                )
            )
            .first()
        )
        return Response(OrganizationSerializer(organization).data)

    def patch(self, request: Request) -> Response:
        membership = resolve_membership(request)
        if membership.role not in ORG_ADMIN_ROLES:
            return Response(
                {
                    "error": {
                        "code": "PERMISSION_DENIED",
                        "message": "Only an owner or admin can change organization settings.",
                        "fields": {},
                    }
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = OrganizationSerializer(
            membership.organization, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        record_audit(
            action=AuditAction.ORGANIZATION_UPDATED,
            organization=membership.organization,
            request=request,
            actor_user=request.user,
            resource=membership.organization,
            metadata={"fields": sorted(serializer.validated_data.keys())},
        )
        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(tags=["organizations"]),
    retrieve=extend_schema(tags=["organizations"]),
    create=extend_schema(tags=["organizations"]),
    partial_update=extend_schema(tags=["organizations"]),
    destroy=extend_schema(tags=["organizations"]),
)
class MembershipViewSet(viewsets.ModelViewSet):
    """Staff members of the caller's organization."""

    serializer_class = MembershipSerializer
    queryset = Membership.objects.none()  # real scoping happens in get_queryset()
    permission_classes = [roles(*ORG_ADMIN_ROLES, read_only=("STAFF", "REVIEWER"))]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["role", "status"]
    ordering_fields = ["created_at", "role"]
    ordering = ["user__first_name"]

    def get_queryset(self):
        membership = resolve_membership(self.request)
        return (
            Membership.objects.select_related("user", "organization")
            .filter(organization=membership.organization)
            .order_by("user__first_name", "user__last_name")
        )

    def create(self, request: Request, *args, **kwargs) -> Response:
        actor = resolve_membership(request)
        serializer = MembershipCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        membership, setup_token = invite_member(
            organization=actor.organization,
            invited_by=request.user,
            request=request,
            **serializer.validated_data,
        )

        notify(
            organization=actor.organization,
            notification_type=NotificationType.STAFF_INVITATION,
            user=membership.user,
            channels=(NotificationChannel.EMAIL,),
            context={
                "user_name": membership.user.first_name or membership.user.email,
                "organization_name": actor.organization.name,
                "role_label": membership.get_role_display(),
                "action_url": (
                    f"{settings.FRONTEND_BASE_URL}/reset-password/{setup_token}"
                    if setup_token
                    else f"{settings.FRONTEND_BASE_URL}/login"
                ),
            },
        )
        return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args, **kwargs) -> Response:
        actor = resolve_membership(request)
        membership = self.get_object()
        serializer = MembershipUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        update_member(
            membership=membership,
            actor_membership=actor,
            data=serializer.validated_data,
            request=request,
        )
        return Response(MembershipSerializer(membership).data)

    def destroy(self, request: Request, *args, **kwargs) -> Response:
        actor = resolve_membership(request)
        remove_member(membership=self.get_object(), actor_membership=actor, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(tags=["organizations"], responses={200: dict})
    @action(detail=False, methods=["get"], url_path="roles")
    def role_options(self, request: Request) -> Response:
        from apps.organizations.constants import MembershipRole
        from apps.organizations.services import capabilities_for

        return Response(
            {
                "roles": [
                    {
                        "value": value,
                        "label": label,
                        "capabilities": capabilities_for(value),
                    }
                    for value, label in MembershipRole.choices
                ]
            }
        )
