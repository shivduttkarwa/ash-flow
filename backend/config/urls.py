"""Root URL configuration.

Everything the SPA talks to lives under /api/v1/. Staff endpoints and patient portal
endpoints are separated at the URL level as well as at the authentication level.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.routers import DefaultRouter

from apps.assignments.views import AssignmentViewSet
from apps.audit.views import AuditLogViewSet
from apps.common.views import HealthView, ReadinessView
from apps.documents import views as document_views
from apps.forms.views import (
    AssignableFormsView,
    FieldTypeRegistryView,
    FormTemplateViewSet,
    FormVersionViewSet,
)
from apps.notifications.views import NotificationViewSet
from apps.organizations.views import CurrentOrganizationView, MembershipViewSet
from apps.patients import portal_views
from apps.patients.views import PatientViewSet
from apps.reports.views import ActivityReportView, DashboardView, SubmissionReportView
from apps.schedules.views import FormScheduleViewSet
from apps.submissions.views import SubmissionViewSet

router = DefaultRouter()
router.register("patients", PatientViewSet, basename="patient")
router.register("forms", FormTemplateViewSet, basename="form")
router.register("form-versions", FormVersionViewSet, basename="form-version")
router.register("assignments", AssignmentViewSet, basename="assignment")
router.register("submissions", SubmissionViewSet, basename="submission")
router.register("schedules", FormScheduleViewSet, basename="schedule")
router.register("members", MembershipViewSet, basename="member")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")

portal_patterns = [
    path("access/verify/", portal_views.AccessVerifyView.as_view(), name="portal-access-verify"),
    path("access/resume/", portal_views.AccessResumeView.as_view(), name="portal-access-resume"),
    path("access/confirm/", portal_views.AccessConfirmView.as_view(), name="portal-access-confirm"),
    path("logout/", portal_views.PortalLogoutView.as_view(), name="portal-logout"),
    path("session/", portal_views.PortalSessionView.as_view(), name="portal-session"),
    path("dashboard/", portal_views.PortalDashboardView.as_view(), name="portal-dashboard"),
    path(
        "assignments/",
        portal_views.PortalAssignmentListView.as_view(),
        name="portal-assignments",
    ),
    path(
        "assignments/<uuid:assignment_id>/",
        portal_views.PortalAssignmentDetailView.as_view(),
        name="portal-assignment-detail",
    ),
    path(
        "assignments/<uuid:assignment_id>/draft/",
        portal_views.PortalDraftView.as_view(),
        name="portal-assignment-draft",
    ),
    path(
        "assignments/<uuid:assignment_id>/submit/",
        portal_views.PortalSubmitView.as_view(),
        name="portal-assignment-submit",
    ),
    path(
        "submissions/",
        portal_views.PortalSubmissionListView.as_view(),
        name="portal-submissions",
    ),
    path(
        "submissions/<uuid:submission_id>/",
        portal_views.PortalSubmissionDetailView.as_view(),
        name="portal-submission-detail",
    ),
    path("profile/", portal_views.PortalProfileView.as_view(), name="portal-profile"),
    path(
        "notifications/",
        portal_views.PortalNotificationListView.as_view(),
        name="portal-notifications",
    ),
    path(
        "uploads/",
        document_views.PatientUploadRequestView.as_view(),
        name="portal-upload-request",
    ),
    path(
        "uploads/<uuid:document_id>/confirm/",
        document_views.PatientUploadConfirmView.as_view(),
        name="portal-upload-confirm",
    ),
    path(
        "documents/<uuid:document_id>/download/",
        document_views.PatientDocumentDownloadView.as_view(),
        name="portal-document-download",
    ),
]

document_patterns = [
    path("", document_views.StaffUploadRequestView.as_view(), name="upload-request"),
    path(
        "<uuid:document_id>/confirm/",
        document_views.StaffUploadConfirmView.as_view(),
        name="upload-confirm",
    ),
    path(
        "<uuid:document_id>/download/",
        document_views.StaffDocumentDownloadView.as_view(),
        name="document-download",
    ),
    path(
        "<uuid:document_id>/",
        document_views.StaffDocumentDeleteView.as_view(),
        name="document-delete",
    ),
]

api_v1_patterns = [
    path("auth/", include("apps.accounts.urls")),
    path("organization/", CurrentOrganizationView.as_view(), name="current-organization"),
    path("form-field-types/", FieldTypeRegistryView.as_view(), name="form-field-types"),
    path("assignable-forms/", AssignableFormsView.as_view(), name="assignable-forms"),
    path("reports/dashboard/", DashboardView.as_view(), name="report-dashboard"),
    path("reports/activity/", ActivityReportView.as_view(), name="report-activity"),
    path("reports/submissions/", SubmissionReportView.as_view(), name="report-submissions"),
    path("documents/", include((document_patterns, "documents"))),
    path("patient/", include((portal_patterns, "portal"))),
    path("", include(router.urls)),
]

urlpatterns = [
    path(getattr(settings, "ADMIN_URL", "admin/"), admin.site.urls),
    path("health/", HealthView.as_view(), name="health"),
    path("ready/", ReadinessView.as_view(), name="ready"),
    path("api/v1/", include((api_v1_patterns, "v1"))),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = "Ash Flow administration"
admin.site.site_title = "Ash Flow"
admin.site.index_title = "Platform management"
