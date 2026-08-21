"""Document upload and download endpoints for both staff and patients."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assignments.models import FormAssignment
from apps.common.exceptions import NotFoundError
from apps.common.permissions import IsOrganizationMember, IsPatientSession, resolve_membership
from apps.common.throttles import UploadThrottle
from apps.documents.models import Document
from apps.documents.services import (
    confirm_upload,
    delete_document,
    download_url,
    request_upload,
)
from apps.patients.authentication import PatientSessionAuthentication
from apps.patients.models import Patient


class UploadRequestSerializer(serializers.Serializer):
    filename = serializers.CharField(max_length=200)
    content_type = serializers.CharField(max_length=120)
    size_bytes = serializers.IntegerField(min_value=1)
    assignment_id = serializers.UUIDField(required=False, allow_null=True)
    patient_id = serializers.UUIDField(required=False, allow_null=True)
    field_key = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = (
            "id",
            "original_filename",
            "content_type",
            "size_bytes",
            "status",
            "field_key",
            "created_at",
            "uploaded_at",
        )
        read_only_fields = fields


def _upload_payload(document: Document, presigned) -> dict:
    return {
        "document": DocumentSerializer(document).data,
        "upload": {
            "url": presigned.url,
            "method": presigned.method,
            "headers": presigned.headers,
            "expires_in": presigned.expires_in,
        },
    }


@extend_schema(tags=["documents"], request=UploadRequestSerializer, responses={201: dict})
class StaffUploadRequestView(APIView):
    """Staff request a signed upload for a patient's record."""

    permission_classes = [IsOrganizationMember]
    throttle_classes = [UploadThrottle]

    def post(self, request: Request) -> Response:
        membership = resolve_membership(request)
        serializer = UploadRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        patient = None
        if data.get("patient_id"):
            patient = Patient.objects.filter(
                id=data["patient_id"], organization=membership.organization
            ).first()
            if patient is None:
                raise NotFoundError("That patient is not available.")

        assignment = None
        if data.get("assignment_id"):
            assignment = FormAssignment.objects.filter(
                id=data["assignment_id"], organization=membership.organization
            ).first()
            if assignment is None:
                raise NotFoundError("That assignment is not available.")

        document, presigned = request_upload(
            organization=membership.organization,
            filename=data["filename"],
            content_type=data["content_type"],
            size_bytes=data["size_bytes"],
            patient=patient,
            assignment=assignment,
            field_key=data["field_key"],
            uploaded_by_user=request.user,
            request=request,
        )
        return Response(_upload_payload(document, presigned), status=status.HTTP_201_CREATED)


@extend_schema(tags=["documents"], request=None, responses={200: DocumentSerializer})
class StaffUploadConfirmView(APIView):
    permission_classes = [IsOrganizationMember]

    def post(self, request: Request, document_id) -> Response:
        membership = resolve_membership(request)
        document = Document.objects.filter(
            id=document_id, organization=membership.organization
        ).first()
        if document is None:
            raise NotFoundError("That file is not available.")
        confirm_upload(document=document, request=request, actor_user=request.user)
        return Response(DocumentSerializer(document).data)


@extend_schema(tags=["documents"], responses={200: dict})
class StaffDocumentDownloadView(APIView):
    """Returns a short-lived signed URL rather than proxying the bytes."""

    permission_classes = [IsOrganizationMember]

    def get(self, request: Request, document_id) -> Response:
        membership = resolve_membership(request)
        document = Document.objects.filter(
            id=document_id, organization=membership.organization
        ).first()
        if document is None:
            raise NotFoundError("That file is not available.")
        url = download_url(document=document, request=request, actor_user=request.user)
        return Response({"url": url, "filename": document.original_filename})


@extend_schema(tags=["documents"], responses={204: None})
class StaffDocumentDeleteView(APIView):
    permission_classes = [IsOrganizationMember]

    def delete(self, request: Request, document_id) -> Response:
        membership = resolve_membership(request)
        document = Document.objects.filter(
            id=document_id, organization=membership.organization
        ).first()
        if document is None:
            raise NotFoundError("That file is not available.")
        delete_document(document=document, request=request, actor_user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class _PatientDocumentView(APIView):
    authentication_classes = [PatientSessionAuthentication]
    permission_classes = [IsPatientSession]

    def get_document(self, request, document_id) -> Document:
        document = Document.objects.filter(
            id=document_id, organization=request.patient.organization, patient=request.patient
        ).first()
        if document is None:
            raise NotFoundError("That file is not available.")
        return document


@extend_schema(tags=["patient-portal"], request=UploadRequestSerializer, responses={201: dict})
class PatientUploadRequestView(_PatientDocumentView):
    """A patient may only upload against their own open assignment."""

    throttle_classes = [UploadThrottle]

    def post(self, request: Request) -> Response:
        serializer = UploadRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        assignment = FormAssignment.objects.filter(
            id=data.get("assignment_id"), patient=request.patient
        ).first()
        if assignment is None:
            raise NotFoundError("That form is not available.")
        if not assignment.can_accept_submission():
            from apps.common.exceptions import ConflictError

            raise ConflictError("This form is no longer accepting attachments.")

        document, presigned = request_upload(
            organization=request.patient.organization,
            filename=data["filename"],
            content_type=data["content_type"],
            size_bytes=data["size_bytes"],
            patient=request.patient,
            assignment=assignment,
            field_key=data["field_key"],
            uploaded_by_patient=request.patient,
            request=request,
        )
        return Response(_upload_payload(document, presigned), status=status.HTTP_201_CREATED)


@extend_schema(tags=["patient-portal"], request=None, responses={200: DocumentSerializer})
class PatientUploadConfirmView(_PatientDocumentView):
    def post(self, request: Request, document_id) -> Response:
        document = self.get_document(request, document_id)
        confirm_upload(document=document, request=request, actor_patient=request.patient)
        return Response(DocumentSerializer(document).data)


@extend_schema(tags=["patient-portal"], responses={200: dict})
class PatientDocumentDownloadView(_PatientDocumentView):
    def get(self, request: Request, document_id) -> Response:
        document = self.get_document(request, document_id)
        url = download_url(document=document, request=request, actor_patient=request.patient)
        return Response({"url": url, "filename": document.original_filename})
