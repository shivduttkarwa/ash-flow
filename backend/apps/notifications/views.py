"""In-app notification feed for staff."""

from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.mixins import OrganizationScopedMixin
from apps.common.permissions import IsOrganizationMember
from apps.notifications.constants import NotificationChannel
from apps.notifications.models import Notification
from apps.notifications.serializers import NotificationSerializer


@extend_schema(tags=["notifications"])
class NotificationViewSet(OrganizationScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsOrganizationMember]
    ordering = ["-created_at"]
    queryset = Notification.objects.all()

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(recipient_user=self.request.user, channel=NotificationChannel.IN_APP)
            .order_by("-created_at")
        )

    @extend_schema(responses={200: dict})
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request: Request) -> Response:
        return Response({"count": self.get_queryset().unread().count()})

    @extend_schema(request=None, responses={200: NotificationSerializer})
    @action(detail=True, methods=["post"], url_path="read")
    def mark_read(self, request: Request, pk=None) -> Response:
        notification = self.get_object()
        notification.mark_read()
        return Response(NotificationSerializer(notification).data)

    @extend_schema(request=None, responses={200: dict})
    @action(detail=False, methods=["post"], url_path="read-all")
    def mark_all_read(self, request: Request) -> Response:
        updated = self.get_queryset().unread().update(read_at=timezone.now())
        return Response({"updated": updated})
