"""Authentication endpoints.

Tokens are delivered as HttpOnly cookies; the response body never contains them.
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.middleware.csrf import get_token
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import (
    clear_auth_cookies,
    issue_tokens,
    rotate_refresh,
    set_auth_cookies,
)
from apps.accounts.models import PasswordResetToken
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    MembershipSummarySerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileUpdateSerializer,
    UserSerializer,
)
from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import ApplicationError
from apps.common.throttles import LoginThrottle, PasswordResetThrottle
from apps.common.utils import generate_token, hash_token
from apps.notifications.constants import NotificationChannel, NotificationType
from apps.notifications.messages import render as render_message
from apps.notifications.services import notify
from apps.organizations.constants import MembershipStatus, OrganizationStatus
from apps.organizations.models import Membership
from apps.organizations.services import capabilities_for

User = get_user_model()


def _session_payload(user, request) -> dict:
    memberships = list(
        Membership.objects.select_related("organization")
        .filter(
            user=user,
            status=MembershipStatus.ACTIVE,
            organization__status=OrganizationStatus.ACTIVE,
        )
        .order_by("created_at")
    )
    requested = request.META.get("HTTP_X_ORGANIZATION", "").strip()
    active = next((m for m in memberships if str(m.organization_id) == requested), None) or (
        memberships[0] if memberships else None
    )

    return {
        "user": UserSerializer(user).data,
        "memberships": MembershipSummarySerializer(memberships, many=True).data,
        "active_organization_id": str(active.organization_id) if active else None,
        "role": active.role if active else None,
        "capabilities": capabilities_for(active.role if active else None),
    }


@extend_schema(tags=["auth"], auth=[], responses={200: dict})
class CSRFView(APIView):
    """Issues the CSRF cookie the SPA echoes back in `X-CSRFToken`."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response({"csrf_token": get_token(request._request)})


@extend_schema(
    tags=["auth"],
    auth=[],
    request=LoginSerializer,
    responses={200: dict, 400: dict, 429: dict},
    description="Sign in with email and password. Sets HttpOnly session cookies.",
)
class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            record_audit(
                action=AuditAction.USER_LOGIN_FAILED,
                request=request,
                metadata={"email_domain": _domain(request.data.get("email"))},
            )
            serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        access, refresh = issue_tokens(user)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])

        payload = _session_payload(user, request)
        response = Response(payload, status=status.HTTP_200_OK)
        set_auth_cookies(response, access, refresh)
        get_token(request._request)

        record_audit(
            action=AuditAction.USER_LOGIN,
            request=request,
            actor_user=user,
            organization=None,
            resource_type="User",
            resource_id=user.id,
        )
        return response


@extend_schema(tags=["auth"], request=None, responses={200: dict})
class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        user = request.user if getattr(request.user, "is_authenticated", False) else None
        if user is not None:
            record_audit(action=AuditAction.USER_LOGOUT, request=request, actor_user=user)
        response = Response({"detail": "Signed out."})
        return clear_auth_cookies(response)


@extend_schema(tags=["auth"], auth=[], request=None, responses={200: dict, 401: dict})
class RefreshView(APIView):
    """Exchanges the refresh cookie for a new access cookie."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        raw_refresh = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH)
        if not raw_refresh:
            return clear_auth_cookies(
                Response(
                    {
                        "error": {
                            "code": "NOT_AUTHENTICATED",
                            "message": "Your session has expired. Please sign in again.",
                            "fields": {},
                        }
                    },
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            )
        access, refresh = rotate_refresh(raw_refresh)
        response = Response({"detail": "Session refreshed."})
        return set_auth_cookies(response, access, refresh)


@extend_schema_view(
    get=extend_schema(tags=["auth"], responses={200: dict}),
)
class SessionView(APIView):
    """The signed-in user, their memberships and their capabilities."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(_session_payload(request.user, request))


@extend_schema(tags=["auth"], request=ProfileUpdateSerializer, responses={200: UserSerializer})
class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request: Request) -> Response:
        serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)


@extend_schema(tags=["auth"], request=ChangePasswordSerializer, responses={200: dict})
class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        record_audit(
            action=AuditAction.USER_PASSWORD_CHANGED, request=request, actor_user=request.user
        )
        access, refresh = issue_tokens(request.user)
        response = Response({"detail": "Your password has been updated."})
        return set_auth_cookies(response, access, refresh)


@extend_schema(
    tags=["auth"],
    auth=[],
    request=PasswordResetRequestSerializer,
    responses={200: dict},
    description="Always returns 200 so the endpoint cannot be used to discover accounts.",
)
class PasswordResetRequestView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request: Request) -> Response:
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower()

        user = User.objects.filter(email=email, is_active=True).first()
        if user is not None:
            raw_token = generate_token()
            PasswordResetToken.issue(user, raw_token, ttl_seconds=3600)
            membership = Membership.objects.select_related("organization").filter(user=user).first()
            context = {
                "user_name": user.first_name or user.email,
                "expires_in_minutes": 60,
                "action_url": f"{settings.FRONTEND_BASE_URL}/reset-password/{raw_token}",
            }
            if membership is not None:
                notify(
                    organization=membership.organization,
                    notification_type=NotificationType.PASSWORD_RESET,
                    user=user,
                    channels=(NotificationChannel.EMAIL,),
                    context=context,
                )
            else:
                # A user with no organization yet (for example a fresh superuser) still
                # needs the email, but there is no tenant to file the notification under.
                message = render_message(NotificationType.PASSWORD_RESET, context)
                send_mail(
                    subject=message.subject,
                    message="\n\n".join([message.body, message.action_url]),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=True,
                )
            record_audit(
                action=AuditAction.USER_PASSWORD_RESET_REQUESTED,
                request=request,
                actor_user=user,
            )

        return Response(
            {"detail": "If that email address has an account, a reset link is on its way."}
        )


@extend_schema(
    tags=["auth"], auth=[], request=PasswordResetConfirmSerializer, responses={200: dict, 400: dict}
)
class PasswordResetConfirmView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request: Request) -> Response:
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        record = (
            PasswordResetToken.objects.select_related("user")
            .filter(token_hash=hash_token(serializer.validated_data["token"]))
            .first()
        )
        if record is None or not record.is_usable:
            raise ApplicationError(
                "This reset link has expired. Please request a new one.",
                code="RESET_TOKEN_INVALID",
            )

        user = record.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        record.used_at = timezone.now()
        record.save(update_fields=["used_at", "updated_at"])

        record_audit(
            action=AuditAction.USER_PASSWORD_RESET_COMPLETED, request=request, actor_user=user
        )
        return Response({"detail": "Your password has been set. You can now sign in."})


def _domain(email) -> str:
    if not isinstance(email, str) or "@" not in email:
        return ""
    return email.rsplit("@", 1)[-1][:80]
