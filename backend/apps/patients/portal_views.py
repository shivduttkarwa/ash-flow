"""Patient portal API.

Everything here is scoped to the authenticated patient. Assignments, submissions and
documents are always looked up with `patient=request.patient`, so an id belonging to
someone else simply does not exist as far as these endpoints are concerned.
"""

from __future__ import annotations

from django.middleware.csrf import get_token
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assignments.constants import (
    COMPLETED_STATUSES,
    OPEN_ASSIGNMENT_STATUSES,
    AssignmentStatus,
)
from apps.assignments.models import FormAssignment
from apps.assignments.serializers import PatientAssignmentSerializer
from apps.audit.constants import AuditAction
from apps.audit.services import record as record_audit
from apps.common.exceptions import NotFoundError
from apps.common.permissions import IsPatientSession
from apps.common.throttles import OTPRequestThrottle, OTPVerifyThrottle, PatientAccessThrottle
from apps.patients.authentication import (
    PatientSessionAuthentication,
    clear_patient_cookie,
    set_patient_cookie,
)
from apps.patients.serializers import (
    AccessChallengeSerializer,
    AccessConfirmSerializer,
    AccessResumeSerializer,
    AccessVerifySerializer,
    PatientProfileSerializer,
)
from apps.patients.services import (
    resolve_access_reference,
    start_challenge,
    start_challenge_for_access,
    update_patient_self_service,
    verify_challenge,
)
from apps.submissions.models import SubmissionDraft
from apps.submissions.serializers import (
    DraftSaveSerializer,
    DraftSerializer,
    SubmissionDetailSerializer,
    SubmissionListSerializer,
    SubmitSerializer,
)
from apps.submissions.services import save_draft, submit


class PatientPortalView(APIView):
    """Base class wiring patient authentication and permissions."""

    authentication_classes = [PatientSessionAuthentication]
    permission_classes = [IsPatientSession]

    @property
    def patient(self):
        return self.request.patient

    def assignments(self):
        return (
            FormAssignment.objects.filter(patient=self.patient)
            .select_related("form_template", "form_version", "organization")
            .order_by("due_at", "-assigned_at")
        )

    def get_assignment(self, assignment_id):
        assignment = self.assignments().filter(id=assignment_id).first()
        if assignment is None:
            raise NotFoundError("That form is not available.")
        return assignment


# ---------------------------------------------------------------------------------------
# Sign in
# ---------------------------------------------------------------------------------------


@extend_schema(
    tags=["patient-portal"],
    auth=[],
    request=AccessVerifySerializer,
    responses={200: AccessChallengeSerializer},
)
class AccessVerifyView(APIView):
    """Step 1 from an invitation link: confirm the token and send a one-time code."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [OTPRequestThrottle]

    def post(self, request: Request) -> Response:
        serializer = AccessVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge = start_challenge(raw_token=serializer.validated_data["token"], request=request)
        response = Response(AccessChallengeSerializer(challenge).data)
        get_token(request._request)
        return response


@extend_schema(
    tags=["patient-portal"],
    auth=[],
    request=AccessResumeSerializer,
    responses={200: AccessChallengeSerializer},
)
class AccessResumeView(APIView):
    """Step 1 from a reminder link: the reference identifies the grant, the code proves identity."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [PatientAccessThrottle]

    def post(self, request: Request) -> Response:
        serializer = AccessResumeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access = resolve_access_reference(serializer.validated_data["reference"])
        challenge = start_challenge_for_access(access=access, request=request)
        response = Response(AccessChallengeSerializer(challenge).data)
        get_token(request._request)
        return response


@extend_schema(
    tags=["patient-portal"],
    auth=[],
    request=AccessConfirmSerializer,
    responses={200: PatientProfileSerializer},
)
class AccessConfirmView(APIView):
    """Step 2: exchange the code for a portal session cookie."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [OTPVerifyThrottle]

    def post(self, request: Request) -> Response:
        serializer = AccessConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access, session_token = verify_challenge(
            challenge_id=str(serializer.validated_data["challenge_id"]),
            code=serializer.validated_data["code"],
            request=request,
        )
        response = Response(
            {
                "patient": PatientProfileSerializer(access.patient).data,
                "expires_in": None,
            }
        )
        get_token(request._request)
        return set_patient_cookie(response, session_token)


@extend_schema(tags=["patient-portal"], request=None, responses={200: dict})
class PortalLogoutView(APIView):
    authentication_classes = [PatientSessionAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        patient = getattr(request, "patient", None)
        if patient is not None:
            record_audit(
                action=AuditAction.PATIENT_SESSION_ENDED,
                organization=patient.organization,
                request=request,
                actor_patient=patient,
                resource=patient,
            )
        return clear_patient_cookie(Response({"detail": "Signed out."}))


@extend_schema(tags=["patient-portal"], responses={200: PatientProfileSerializer})
class PortalSessionView(PatientPortalView):
    def get(self, request: Request) -> Response:
        return Response({"patient": PatientProfileSerializer(self.patient).data})


# ---------------------------------------------------------------------------------------
# Dashboard and forms
# ---------------------------------------------------------------------------------------


@extend_schema(tags=["patient-portal"], responses={200: dict})
class PortalDashboardView(PatientPortalView):
    def get(self, request: Request) -> Response:
        now = timezone.now()
        end_of_day = now.replace(hour=23, minute=59, second=59, microsecond=999999)

        open_assignments = list(self.assignments().filter(status__in=OPEN_ASSIGNMENT_STATUSES))
        in_progress = [
            assignment
            for assignment in open_assignments
            if assignment.status in (AssignmentStatus.IN_PROGRESS, AssignmentStatus.REOPENED)
        ]
        overdue = [
            assignment
            for assignment in open_assignments
            if assignment.due_at and assignment.due_at < now
        ]
        due_today = [
            assignment
            for assignment in open_assignments
            if assignment.due_at and now <= assignment.due_at <= end_of_day
        ]

        from apps.submissions.models import Submission

        recent = (
            Submission.objects.filter(patient=self.patient)
            .with_related()
            .order_by("-submitted_at")[:5]
        )

        return Response(
            {
                "patient": PatientProfileSerializer(self.patient).data,
                "counts": {
                    "pending": len(open_assignments),
                    "due_today": len(due_today),
                    "overdue": len(overdue),
                    "in_progress": len(in_progress),
                },
                "pending": PatientAssignmentSerializer(open_assignments, many=True).data,
                "recent_submissions": SubmissionListSerializer(recent, many=True).data,
            }
        )


@extend_schema(tags=["patient-portal"], responses={200: PatientAssignmentSerializer(many=True)})
class PortalAssignmentListView(PatientPortalView):
    def get(self, request: Request) -> Response:
        queryset = self.assignments()
        state = request.query_params.get("state", "open")
        if state == "open":
            queryset = queryset.filter(status__in=OPEN_ASSIGNMENT_STATUSES)
        elif state == "completed":
            queryset = queryset.filter(status__in=COMPLETED_STATUSES)
        return Response(PatientAssignmentSerializer(queryset, many=True).data)


@extend_schema(tags=["patient-portal"], responses={200: dict})
class PortalAssignmentDetailView(PatientPortalView):
    """The form to fill in: schema, any saved draft, and what the patient may do next."""

    def get(self, request: Request, assignment_id) -> Response:
        assignment = self.get_assignment(assignment_id)
        draft = SubmissionDraft.objects.filter(assignment=assignment).first()
        last_submission = (
            assignment.submissions.filter(is_current=True).select_related("form_version").first()
        )
        return Response(
            {
                "assignment": PatientAssignmentSerializer(assignment).data,
                "form": {
                    "id": str(assignment.form_version_id),
                    "name": assignment.form_template.name,
                    "description": assignment.form_template.description,
                    "version": assignment.form_version.version,
                    "schema": assignment.form_version.schema,
                },
                "draft": DraftSerializer(draft).data if draft else None,
                "can_submit": assignment.can_accept_submission(),
                "last_submission": (
                    SubmissionDetailSerializer(last_submission).data
                    if last_submission and not assignment.can_accept_submission()
                    else None
                ),
                "reopen_reason": (
                    last_submission.reopen_reason
                    if last_submission and assignment.status == AssignmentStatus.REOPENED
                    else ""
                ),
            }
        )


@extend_schema(
    tags=["patient-portal"], request=DraftSaveSerializer, responses={200: DraftSerializer}
)
class PortalDraftView(PatientPortalView):
    """Autosave endpoint. Called on a debounce, not on every keystroke."""

    def put(self, request: Request, assignment_id) -> Response:
        assignment = self.get_assignment(assignment_id)
        serializer = DraftSaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = save_draft(
            assignment=assignment,
            answers=serializer.validated_data["answers"],
            current_section=serializer.validated_data["current_section"],
            request=request,
        )
        return Response(DraftSerializer(draft).data)


@extend_schema(
    tags=["patient-portal"], request=SubmitSerializer, responses={201: SubmissionDetailSerializer}
)
class PortalSubmitView(PatientPortalView):
    def post(self, request: Request, assignment_id) -> Response:
        assignment = self.get_assignment(assignment_id)
        serializer = SubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = submit(
            assignment=assignment,
            answers=serializer.validated_data["answers"],
            submitted_by_patient=True,
            request=request,
        )
        return Response(SubmissionDetailSerializer(submission).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=["patient-portal"], responses={200: SubmissionListSerializer(many=True)})
class PortalSubmissionListView(PatientPortalView):
    def get(self, request: Request) -> Response:
        from apps.submissions.models import Submission

        queryset = (
            Submission.objects.filter(patient=self.patient)
            .with_related()
            .order_by("-submitted_at")[:200]
        )
        return Response(SubmissionListSerializer(queryset, many=True).data)


@extend_schema(tags=["patient-portal"], responses={200: SubmissionDetailSerializer})
class PortalSubmissionDetailView(PatientPortalView):
    def get(self, request: Request, submission_id) -> Response:
        from apps.submissions.models import Submission

        submission = (
            Submission.objects.filter(id=submission_id, patient=self.patient).with_related().first()
        )
        if submission is None:
            raise NotFoundError("That submission is not available.")
        return Response(SubmissionDetailSerializer(submission).data)


@extend_schema_view(
    get=extend_schema(tags=["patient-portal"], responses={200: PatientProfileSerializer}),
    patch=extend_schema(
        tags=["patient-portal"],
        request=PatientProfileSerializer,
        responses={200: PatientProfileSerializer},
    ),
)
class PortalProfileView(PatientPortalView):
    def get(self, request: Request) -> Response:
        return Response(PatientProfileSerializer(self.patient).data)

    def patch(self, request: Request) -> Response:
        serializer = PatientProfileSerializer(self.patient, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        patient = update_patient_self_service(
            patient=self.patient, data=serializer.validated_data, request=request
        )
        return Response(PatientProfileSerializer(patient).data)


@extend_schema(tags=["patient-portal"], responses={200: dict})
class PortalNotificationListView(PatientPortalView):
    def get(self, request: Request) -> Response:
        from apps.notifications.constants import NotificationChannel
        from apps.notifications.models import Notification
        from apps.notifications.serializers import NotificationSerializer

        queryset = Notification.objects.filter(
            recipient_patient=self.patient, channel=NotificationChannel.IN_APP
        ).order_by("-created_at")[:50]
        return Response(
            {
                "results": NotificationSerializer(queryset, many=True).data,
                "unread_count": Notification.objects.filter(
                    recipient_patient=self.patient,
                    channel=NotificationChannel.IN_APP,
                    read_at__isnull=True,
                ).count(),
            }
        )
