"""Patient records, archiving and secure portal access."""

from __future__ import annotations

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.assignments.constants import AssignmentStatus
from apps.common.exceptions import ConflictError, RateLimited
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    make_access,
    make_assignment,
    make_form,
    make_organization,
    make_patient,
    make_staff,
)
from apps.common.utils import hash_token
from apps.organizations.constants import MembershipRole
from apps.patients.constants import PatientStatus
from apps.patients.models import AccessChallenge, Patient, PatientAccess
from apps.patients.services import (
    PatientAccessError,
    archive_patient,
    create_patient,
    next_patient_number,
    start_challenge,
    verify_challenge,
)


class PatientModelTests(TestCase):
    def setUp(self):
        self.organization = make_organization()

    def test_patient_numbers_are_allocated_sequentially(self):
        first = make_patient(self.organization)
        second = make_patient(self.organization)
        self.assertEqual(first.patient_number, "P-00001")
        self.assertEqual(second.patient_number, "P-00002")

    def test_patient_numbers_are_unique_within_an_organization(self):
        create_patient(
            organization=self.organization,
            data={
                "first_name": "A",
                "last_name": "B",
                "email": "a@example.com",
                "patient_number": "CUSTOM-1",
            },
        )
        with self.assertRaises(ConflictError):
            create_patient(
                organization=self.organization,
                data={
                    "first_name": "C",
                    "last_name": "D",
                    "email": "c@example.com",
                    "patient_number": "CUSTOM-1",
                },
            )

    def test_the_same_patient_number_may_exist_in_another_organization(self):
        other = make_organization()
        create_patient(
            organization=self.organization,
            data={
                "first_name": "A",
                "last_name": "B",
                "email": "a@example.com",
                "patient_number": "SHARED",
            },
        )
        create_patient(
            organization=other,
            data={
                "first_name": "C",
                "last_name": "D",
                "email": "c@example.com",
                "patient_number": "SHARED",
            },
        )
        self.assertEqual(Patient.objects.filter(patient_number="SHARED").count(), 2)

    def test_next_number_continues_after_a_custom_number(self):
        make_patient(self.organization)
        self.assertEqual(next_patient_number(self.organization), "P-00002")

    def test_archiving_is_soft_and_closes_open_work(self):
        patient = make_patient(self.organization)
        template = make_form(self.organization)
        assignment = make_assignment(self.organization, patient, template.current_version)
        make_access(patient)

        archive_patient(patient=patient)
        patient.refresh_from_db()
        assignment.refresh_from_db()

        self.assertEqual(patient.status, PatientStatus.ARCHIVED)
        self.assertIsNotNone(patient.archived_at)
        self.assertEqual(assignment.status, AssignmentStatus.CANCELLED)
        self.assertFalse(PatientAccess.objects.filter(patient=patient).usable().exists())
        self.assertTrue(Patient.objects.filter(pk=patient.pk).exists())

    def test_search_matches_name_number_phone_and_email(self):
        patient = make_patient(
            self.organization,
            first_name="Gwen",
            last_name="Alvarez",
            email="gwen.alvarez@example.com",
            phone="+61 400 987 654",
        )
        for term in ("Gwen", "Alvarez", patient.patient_number, "987 654", "gwen.alvarez"):
            self.assertIn(
                patient,
                list(Patient.objects.filter(organization=self.organization).search(term)),
                f"search failed for {term!r}",
            )


class PatientAccessTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.patient = make_patient(self.organization)

    def test_only_the_hash_of_the_token_is_stored(self):
        access, raw = make_access(self.patient)
        self.assertNotEqual(access.token_hash, raw)
        self.assertEqual(access.token_hash, hash_token(raw))
        self.assertNotIn(raw, str(PatientAccess.objects.values_list()))

    def test_a_token_can_be_looked_up_by_its_hash(self):
        access, raw = make_access(self.patient)
        self.assertEqual(PatientAccess.find_by_raw_token(raw), access)
        self.assertIsNone(PatientAccess.find_by_raw_token("not-a-real-token"))

    def test_revoked_access_is_not_usable(self):
        access, raw = make_access(self.patient)
        access.revoke()
        self.assertFalse(access.is_usable)
        with self.assertRaises(PatientAccessError):
            start_challenge(raw_token=raw)

    def test_expired_access_is_not_usable(self):
        access, raw = make_access(self.patient)
        PatientAccess.objects.filter(pk=access.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        with self.assertRaises(PatientAccessError):
            start_challenge(raw_token=raw)

    def test_access_for_an_archived_patient_is_not_usable(self):
        access, raw = make_access(self.patient)
        archive_patient(patient=self.patient)
        access.refresh_from_db()
        self.assertFalse(access.is_usable)

    def test_challenge_stores_only_the_hash_of_the_code(self):
        _, raw = make_access(self.patient)
        challenge = start_challenge(raw_token=raw)
        self.assertEqual(len(challenge.code_hash), 64)
        self.assertIsNotNone(challenge.destination_hint)
        self.assertNotIn("@", challenge.destination_hint.split("@")[0])

    def test_wrong_code_is_rejected_and_counted(self):
        _, raw = make_access(self.patient)
        challenge = start_challenge(raw_token=raw)
        with self.assertRaises(PatientAccessError):
            verify_challenge(challenge_id=str(challenge.id), code="000000")
        challenge.refresh_from_db()
        self.assertEqual(challenge.attempts, 1)

    def test_a_code_can_only_be_used_once(self):
        from apps.notifications.models import Notification

        _, raw = make_access(self.patient)
        challenge = start_challenge(raw_token=raw)
        code = _code_from_notifications(Notification, self.patient)

        verify_challenge(challenge_id=str(challenge.id), code=code)
        with self.assertRaises(PatientAccessError):
            verify_challenge(challenge_id=str(challenge.id), code=code)

    def test_expired_code_is_rejected(self):
        from apps.notifications.models import Notification

        _, raw = make_access(self.patient)
        challenge = start_challenge(raw_token=raw)
        code = _code_from_notifications(Notification, self.patient)
        AccessChallenge.objects.filter(pk=challenge.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        with self.assertRaises(PatientAccessError):
            verify_challenge(challenge_id=str(challenge.id), code=code)

    def test_repeated_code_requests_are_limited(self):
        _, raw = make_access(self.patient)
        for _ in range(3):
            start_challenge(raw_token=raw)
        with self.assertRaises(RateLimited):
            start_challenge(raw_token=raw)


def _code_from_notifications(Notification, patient) -> str:
    notification = (
        Notification.objects.filter(recipient_patient=patient, notification_type="ACCESS_OTP")
        .order_by("-created_at")
        .first()
    )
    return next(
        part.rstrip(".") for part in notification.body.split() if part.rstrip(".").isdigit()
    )


class PatientAPITests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.staff, _ = make_staff(self.organization, role=MembershipRole.STAFF)
        self.reviewer, _ = make_staff(self.organization, role=MembershipRole.REVIEWER)

    def test_create_read_update_and_archive(self):
        self.login(self.staff)
        created = self.client.post(
            "/api/v1/patients/",
            {
                "first_name": "John",
                "last_name": "Doe",
                "email": "john.doe@example.com",
                "phone": "+61 400 000 111",
                "date_of_birth": "1968-04-12",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        patient_id = created.data["id"]
        self.assertEqual(created.data["patient_number"], "P-00001")

        fetched = self.client.get(f"/api/v1/patients/{patient_id}/")
        self.assertEqual(fetched.status_code, 200)

        updated = self.client.patch(
            f"/api/v1/patients/{patient_id}/", {"phone": "+61 400 999 888"}, format="json"
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["phone"], "+61 400 999 888")

        archived = self.client.post(f"/api/v1/patients/{patient_id}/archive/", format="json")
        self.assertEqual(archived.status_code, 200)
        self.assertEqual(archived.data["status"], "ARCHIVED")

        listing = self.client.get("/api/v1/patients/")
        self.assertEqual(listing.data["pagination"]["count"], 0)
        with_archived = self.client.get("/api/v1/patients/?include_archived=true")
        self.assertEqual(with_archived.data["pagination"]["count"], 1)

    def test_a_patient_needs_a_contact_method(self):
        self.login(self.staff)
        response = self.client.post(
            "/api/v1/patients/", {"first_name": "No", "last_name": "Contact"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data["error"]["fields"])

    def test_list_includes_workload_columns(self):
        patient = make_patient(self.organization)
        template = make_form(self.organization)
        make_assignment(self.organization, patient, template.current_version)
        make_access(patient)

        self.login(self.staff)
        response = self.client.get("/api/v1/patients/")
        row = response.data["results"][0]
        self.assertEqual(row["open_assignment_count"], 1)
        self.assertTrue(row["has_portal_access"])
        self.assertIsNotNone(row["next_due_at"])

    def test_reviewer_cannot_create_patients(self):
        self.login(self.reviewer)
        response = self.client.post(
            "/api/v1/patients/",
            {"first_name": "A", "last_name": "B", "email": "a@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_access_link_is_returned_once_and_can_be_revoked(self):
        patient = make_patient(self.organization)
        self.login(self.staff)
        created = self.client.post(
            f"/api/v1/patients/{patient.id}/access/create/",
            {"send_invitation": False},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertIn("/portal/access/", created.data["access_url"])
        access_id = created.data["access"]["id"]

        listing = self.client.get(f"/api/v1/patients/{patient.id}/access/")
        self.assertEqual(len(listing.data), 1)
        self.assertNotIn("token", str(listing.data))

        revoked = self.client.post(
            f"/api/v1/patients/{patient.id}/access/{access_id}/revoke/", format="json"
        )
        self.assertEqual(revoked.status_code, 200)
        self.assertIsNotNone(revoked.data["revoked_at"])
        self.assertFalse(revoked.data["is_usable"])

    def test_notes_can_be_added_and_listed(self):
        patient = make_patient(self.organization)
        self.login(self.staff)
        created = self.client.post(
            f"/api/v1/patients/{patient.id}/notes/",
            {"body": "Called to confirm appointment."},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        listing = self.client.get(f"/api/v1/patients/{patient.id}/notes/")
        self.assertEqual(len(listing.data), 1)
        self.assertEqual(listing.data[0]["author_name"], self.staff.full_name)

    def test_timeline_returns_assignments_and_submissions(self):
        patient = make_patient(self.organization)
        template = make_form(self.organization)
        make_assignment(self.organization, patient, template.current_version)
        self.login(self.staff)
        response = self.client.get(f"/api/v1/patients/{patient.id}/timeline/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["assignments"]), 1)
        self.assertEqual(response.data["submissions"], [])
