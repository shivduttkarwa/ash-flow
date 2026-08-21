"""Security tests.

These are the tests that must never be allowed to regress: cross-tenant reads, patients
reaching each other's records, revoked or expired credentials, and privilege escalation.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.assignments.models import FormAssignment
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    full_answers,
    make_access,
    make_assignment,
    make_form,
    make_organization,
    make_patient,
    make_staff,
)
from apps.documents.models import Document
from apps.forms.models import FormVersion
from apps.organizations.constants import MembershipRole
from apps.patients.models import PatientAccess
from apps.submissions.services import submit


class TenantIsolationTests(APITestCase):
    """Two clinics that must never see each other's data."""

    def setUp(self):
        super().setUp()
        self.org_a = make_organization(name="Clinic A")
        self.org_b = make_organization(name="Clinic B")

        self.staff_a, _ = make_staff(self.org_a, role=MembershipRole.ADMIN)
        self.staff_b, _ = make_staff(self.org_b, role=MembershipRole.ADMIN)

        self.patient_a = make_patient(self.org_a, last_name="Alpha")
        self.patient_b = make_patient(self.org_b, last_name="Bravo")

        self.form_a = make_form(self.org_a, name="Form A")
        self.form_b = make_form(self.org_b, name="Form B")

        self.assignment_a = make_assignment(self.org_a, self.patient_a, self.form_a.current_version)
        self.assignment_b = make_assignment(self.org_b, self.patient_b, self.form_b.current_version)
        self.submission_b = submit(assignment=self.assignment_b, answers=full_answers())

    def test_patient_list_only_shows_own_organization(self):
        self.login(self.staff_a)
        response = self.client.get("/api/v1/patients/")
        names = [row["last_name"] for row in response.data["results"]]
        self.assertIn("Alpha", names)
        self.assertNotIn("Bravo", names)

    def test_patient_detail_from_another_organization_is_not_found(self):
        self.login(self.staff_a)
        response = self.client.get(f"/api/v1/patients/{self.patient_b.id}/")
        self.assertEqual(response.status_code, 404)

    def test_patient_from_another_organization_cannot_be_updated(self):
        self.login(self.staff_a)
        original_phone = self.patient_b.phone
        response = self.client.patch(
            f"/api/v1/patients/{self.patient_b.id}/",
            {"phone": "+61 400 777 777"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.patient_b.refresh_from_db()
        self.assertEqual(self.patient_b.phone, original_phone)

    def test_patient_from_another_organization_cannot_be_archived(self):
        self.login(self.staff_a)
        response = self.client.post(f"/api/v1/patients/{self.patient_b.id}/archive/", format="json")
        self.assertEqual(response.status_code, 404)

    def test_forms_are_scoped_to_the_organization(self):
        self.login(self.staff_a)
        listing = self.client.get("/api/v1/forms/")
        self.assertEqual([row["name"] for row in listing.data["results"]], ["Form A"])
        self.assertEqual(self.client.get(f"/api/v1/forms/{self.form_b.id}/").status_code, 404)

    def test_form_versions_are_scoped_to_the_organization(self):
        self.login(self.staff_a)
        response = self.client.get(f"/api/v1/form-versions/{self.form_b.current_version.id}/")
        self.assertEqual(response.status_code, 404)

    def test_a_draft_from_another_organization_cannot_be_edited(self):
        from apps.forms.services import create_draft_version

        draft = create_draft_version(template=self.form_b)
        self.login(self.staff_a)
        response = self.client.put(
            f"/api/v1/form-versions/{draft.id}/schema/",
            {"schema": {"sections": [{"key": "s", "title": "S", "fields": []}]}},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_assignments_are_scoped_to_the_organization(self):
        self.login(self.staff_a)
        listing = self.client.get("/api/v1/assignments/")
        ids = [row["id"] for row in listing.data["results"]]
        self.assertIn(str(self.assignment_a.id), ids)
        self.assertNotIn(str(self.assignment_b.id), ids)
        self.assertEqual(
            self.client.get(f"/api/v1/assignments/{self.assignment_b.id}/").status_code, 404
        )

    def test_an_assignment_from_another_organization_cannot_be_cancelled(self):
        self.login(self.staff_a)
        response = self.client.post(
            f"/api/v1/assignments/{self.assignment_b.id}/cancel/", {}, format="json"
        )
        self.assertEqual(response.status_code, 404)
        self.assignment_b.refresh_from_db()
        self.assertNotEqual(self.assignment_b.status, "CANCELLED")

    def test_submissions_are_scoped_to_the_organization(self):
        self.login(self.staff_a)
        listing = self.client.get("/api/v1/submissions/")
        self.assertEqual(listing.data["pagination"]["count"], 0)
        self.assertEqual(
            self.client.get(f"/api/v1/submissions/{self.submission_b.id}/").status_code, 404
        )

    def test_a_submission_from_another_organization_cannot_be_reviewed(self):
        self.login(self.staff_a)
        response = self.client.post(
            f"/api/v1/submissions/{self.submission_b.id}/review/",
            {"notes": "Not mine"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        self.submission_b.refresh_from_db()
        self.assertIsNone(self.submission_b.reviewed_at)

    def test_a_patient_cannot_be_assigned_a_form_from_another_organization(self):
        self.login(self.staff_a)
        response = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(self.patient_a.id)],
                "form_version_id": str(self.form_b.current_version.id),
                "send_notification": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("form_version_id", response.data["error"]["fields"])

    def test_a_form_cannot_be_assigned_to_a_patient_from_another_organization(self):
        self.login(self.staff_a)
        response = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(self.patient_b.id)],
                "form_version_id": str(self.form_a.current_version.id),
                "send_notification": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            FormAssignment.objects.filter(
                patient=self.patient_b, form_template=self.form_a
            ).exists()
        )

    def test_the_organization_header_cannot_grant_access(self):
        """Passing another tenant's id is rejected rather than honoured."""
        self.login(self.staff_a)
        self.client.credentials(HTTP_X_ORGANIZATION=str(self.org_b.id))
        response = self.client.get("/api/v1/patients/")
        self.assertEqual(response.status_code, 403)

    def test_dashboard_numbers_do_not_leak_across_tenants(self):
        self.login(self.staff_b)
        response = self.client.get("/api/v1/reports/dashboard/")
        self.assertEqual(response.data["patients"]["total"], 1)
        self.assertEqual(response.data["submissions"]["total"], 1)

        self.logout()
        self.login(self.staff_a)
        response = self.client.get("/api/v1/reports/dashboard/")
        self.assertEqual(response.data["patients"]["total"], 1)
        self.assertEqual(response.data["submissions"]["total"], 0)

    def test_audit_log_is_scoped_and_restricted(self):
        self.login(self.staff_a)
        response = self.client.get("/api/v1/audit-logs/")
        self.assertEqual(response.status_code, 200)
        organizations = {row["resource_type"] for row in response.data["results"]}
        self.assertNotIn("Clinic B", organizations)

    def test_a_document_from_another_organization_cannot_be_downloaded(self):
        document = Document.objects.create(
            organization=self.org_b,
            patient=self.patient_b,
            storage_key="organizations/b/file.pdf",
            original_filename="file.pdf",
            content_type="application/pdf",
            size_bytes=1024,
            status="AVAILABLE",
        )
        self.login(self.staff_a)
        response = self.client.get(f"/api/v1/documents/{document.id}/download/")
        self.assertEqual(response.status_code, 404)


class PatientPortalSecurityTests(APITestCase):
    """One patient must never be able to reach another patient's data."""

    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.patient_one = make_patient(self.organization, last_name="One")
        self.patient_two = make_patient(self.organization, last_name="Two")
        self.template = make_form(self.organization)

        self.assignment_one = make_assignment(
            self.organization, self.patient_one, self.template.current_version
        )
        self.assignment_two = make_assignment(
            self.organization, self.patient_two, self.template.current_version
        )
        self.submission_two = submit(assignment=self.assignment_two, answers=full_answers())

        self.access_one, self.token_one = make_access(self.patient_one)

    def test_portal_requires_a_session(self):
        self.assertEqual(self.client.get("/api/v1/patient/dashboard/").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/patient/assignments/").status_code, 401)

    def test_a_patient_only_sees_their_own_assignments(self):
        self.patient_login(self.token_one)
        response = self.client.get("/api/v1/patient/assignments/")
        ids = [row["id"] for row in response.data]
        self.assertIn(str(self.assignment_one.id), ids)
        self.assertNotIn(str(self.assignment_two.id), ids)

    def test_a_patient_cannot_open_another_patients_assignment(self):
        self.patient_login(self.token_one)
        response = self.client.get(f"/api/v1/patient/assignments/{self.assignment_two.id}/")
        self.assertEqual(response.status_code, 404)

    def test_a_patient_cannot_draft_on_another_patients_assignment(self):
        self.patient_login(self.token_one)
        response = self.client.put(
            f"/api/v1/patient/assignments/{self.assignment_two.id}/draft/",
            {"answers": {"weight": 60}},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_a_patient_cannot_submit_another_patients_assignment(self):
        self.patient_login(self.token_one)
        response = self.client.post(
            f"/api/v1/patient/assignments/{self.assignment_two.id}/submit/",
            {"answers": full_answers()},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_a_patient_cannot_read_another_patients_submission(self):
        self.patient_login(self.token_one)
        response = self.client.get(f"/api/v1/patient/submissions/{self.submission_two.id}/")
        self.assertEqual(response.status_code, 404)

    def test_a_patient_cannot_reach_the_staff_api(self):
        self.patient_login(self.token_one)
        for url in (
            "/api/v1/patients/",
            "/api/v1/forms/",
            "/api/v1/assignments/",
            "/api/v1/submissions/",
            "/api/v1/reports/dashboard/",
            "/api/v1/audit-logs/",
        ):
            response = self.client.get(url)
            self.assertIn(
                response.status_code, (401, 403), f"{url} returned {response.status_code}"
            )

    def test_a_revoked_grant_ends_the_session_immediately(self):
        self.patient_login(self.token_one)
        self.assertEqual(self.client.get("/api/v1/patient/dashboard/").status_code, 200)

        self.access_one.revoke()
        response = self.client.get("/api/v1/patient/dashboard/")
        self.assertEqual(response.status_code, 401)

    def test_an_expired_grant_ends_the_session_immediately(self):
        self.patient_login(self.token_one)
        PatientAccess.objects.filter(pk=self.access_one.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        response = self.client.get("/api/v1/patient/dashboard/")
        self.assertEqual(response.status_code, 401)

    def test_an_unknown_token_is_rejected(self):
        response = self.client.post(
            "/api/v1/patient/access/verify/", {"token": "made-up-token"}, format="json"
        )
        self.assertEqual(response.status_code, 401)

    def test_a_wrong_code_does_not_create_a_session(self):
        start = self.client.post(
            "/api/v1/patient/access/verify/", {"token": self.token_one}, format="json"
        )
        response = self.client.post(
            "/api/v1/patient/access/confirm/",
            {"challenge_id": start.data["id"], "code": "000000"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.client.get("/api/v1/patient/dashboard/").status_code, 401)

    def test_otp_attempts_are_capped(self):
        start = self.client.post(
            "/api/v1/patient/access/verify/", {"token": self.token_one}, format="json"
        )
        challenge_id = start.data["id"]
        for _ in range(5):
            self.client.post(
                "/api/v1/patient/access/confirm/",
                {"challenge_id": challenge_id, "code": "000000"},
                format="json",
            )
        response = self.client.post(
            "/api/v1/patient/access/confirm/",
            {"challenge_id": challenge_id, "code": "000000"},
            format="json",
        )
        self.assertIn(response.status_code, (401, 429))

    def test_a_patient_cannot_change_protected_profile_fields(self):
        self.patient_login(self.token_one)
        response = self.client.patch(
            "/api/v1/patient/profile/",
            {"first_name": "Renamed", "patient_number": "HACKED", "phone": "+61 400 555 111"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.patient_one.refresh_from_db()
        self.assertNotEqual(self.patient_one.first_name, "Renamed")
        self.assertNotEqual(self.patient_one.patient_number, "HACKED")
        self.assertEqual(self.patient_one.phone, "+61 400 555 111")

    def test_a_patient_cannot_upload_against_another_patients_assignment(self):
        self.patient_login(self.token_one)
        response = self.client.post(
            "/api/v1/patient/uploads/",
            {
                "filename": "scan.pdf",
                "content_type": "application/pdf",
                "size_bytes": 1000,
                "assignment_id": str(self.assignment_two.id),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 404)


class RolePermissionTests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.owner, self.owner_membership = make_staff(self.organization, role=MembershipRole.OWNER)
        self.admin, _ = make_staff(self.organization, role=MembershipRole.ADMIN)
        self.staff, self.staff_membership = make_staff(self.organization, role=MembershipRole.STAFF)
        self.reviewer, _ = make_staff(self.organization, role=MembershipRole.REVIEWER)

    def test_staff_cannot_manage_members(self):
        self.login(self.staff)
        response = self.client.post(
            "/api/v1/members/",
            {
                "email": "new@example.com",
                "first_name": "New",
                "last_name": "Person",
                "role": "STAFF",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_create_an_owner_above_their_own_rank(self):
        self.login(self.admin)
        response = self.client.post(
            "/api/v1/members/",
            {
                "email": "escalate@example.com",
                "first_name": "Esc",
                "last_name": "Alate",
                "role": "OWNER",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.data["error"]["fields"])

    def test_a_member_cannot_change_their_own_role(self):
        self.login(self.admin)
        membership_id = self.organization.memberships.get(user=self.admin).id
        response = self.client.patch(
            f"/api/v1/members/{membership_id}/", {"role": "OWNER"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_the_last_owner_cannot_be_demoted(self):
        self.login(self.owner)
        response = self.client.patch(
            f"/api/v1/members/{self.owner_membership.id}/", {"role": "ADMIN"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_staff_cannot_change_organization_settings(self):
        self.login(self.staff)
        response = self.client.patch(
            "/api/v1/organization/", {"name": "Renamed Clinic"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_can_change_organization_settings(self):
        self.login(self.admin)
        response = self.client.patch(
            "/api/v1/organization/", {"name": "Renamed Clinic"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Renamed Clinic")

    def test_staff_cannot_read_the_audit_log(self):
        self.login(self.staff)
        self.assertEqual(self.client.get("/api/v1/audit-logs/").status_code, 403)

    def test_reviewer_can_review_but_not_create_assignments(self):
        patient = make_patient(self.organization)
        template = make_form(self.organization)
        self.login(self.reviewer)
        response = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(patient.id)],
                "form_version_id": str(template.current_version.id),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/v1/submissions/").status_code, 200)

    def test_a_user_with_no_membership_is_refused(self):
        from apps.common.tests.factories import make_user

        stranger = make_user()
        self.login(stranger)
        self.assertEqual(self.client.get("/api/v1/patients/").status_code, 403)


class UploadValidationTests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.staff, _ = make_staff(self.organization, role=MembershipRole.STAFF)
        self.patient = make_patient(self.organization)

    def test_executable_uploads_are_refused(self):
        self.login(self.staff)
        response = self.client.post(
            "/api/v1/documents/",
            {
                "filename": "payload.exe",
                "content_type": "application/x-msdownload",
                "size_bytes": 1000,
                "patient_id": str(self.patient.id),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_mismatched_extension_and_type_is_refused(self):
        self.login(self.staff)
        response = self.client.post(
            "/api/v1/documents/",
            {
                "filename": "actually-a-script.js",
                "content_type": "application/pdf",
                "size_bytes": 1000,
                "patient_id": str(self.patient.id),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_oversized_uploads_are_refused(self):
        self.login(self.staff)
        response = self.client.post(
            "/api/v1/documents/",
            {
                "filename": "huge.pdf",
                "content_type": "application/pdf",
                "size_bytes": 200 * 1024 * 1024,
                "patient_id": str(self.patient.id),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("size_bytes", response.data["error"]["fields"])


class ErrorFormatTests(APITestCase):
    def test_errors_use_the_documented_envelope(self):
        response = self.client.post("/api/v1/auth/login/", {"email": "not-an-email"}, format="json")
        self.assertEqual(response.status_code, 400)
        payload = response.data["error"]
        self.assertEqual(set(payload), {"code", "message", "fields", "request_id"})
        self.assertEqual(payload["code"], "VALIDATION_ERROR")
        self.assertIn("email", payload["fields"])

    def test_unauthenticated_requests_use_the_envelope(self):
        response = self.client.get("/api/v1/patients/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error"]["code"], "NOT_AUTHENTICATED")

    def test_responses_carry_a_request_id(self):
        response = self.client.get("/health/")
        self.assertIn("X-Request-ID", response)

    def test_an_inbound_request_id_is_echoed(self):
        response = self.client.get("/health/", HTTP_X_REQUEST_ID="trace-me-123")
        self.assertEqual(response["X-Request-ID"], "trace-me-123")


class VersionIntegrityTests(APITestCase):
    def test_an_unpublished_version_cannot_be_assigned_through_the_api(self):
        organization = make_organization()
        staff, _ = make_staff(organization, role=MembershipRole.ADMIN)
        patient = make_patient(organization)
        template = make_form(organization, publish=False)

        self.login(staff)
        response = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(patient.id)],
                "form_version_id": str(template.draft_version.id),
                "send_notification": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("form_version", response.data["error"]["fields"])

    def test_a_random_version_id_is_rejected(self):
        organization = make_organization()
        staff, _ = make_staff(organization, role=MembershipRole.ADMIN)
        patient = make_patient(organization)

        self.login(staff)
        response = self.client.post(
            "/api/v1/assignments/",
            {
                "patient_ids": [str(patient.id)],
                "form_version_id": "00000000-0000-0000-0000-000000000000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(FormVersion.objects.filter(id__isnull=True).count(), 0)
