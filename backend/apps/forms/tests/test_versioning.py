"""Form versioning rules: one draft, immutable published versions, safe history."""

from __future__ import annotations

import copy

from django.db import IntegrityError
from django.test import TestCase

from apps.common.exceptions import ConflictError, FormValidationError
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    make_organization,
    make_staff,
    simple_schema,
)
from apps.forms.constants import FormStatus, FormVersionStatus
from apps.forms.models import FormVersion, PublishedVersionIsImmutable
from apps.forms.services import (
    create_draft_version,
    create_template,
    duplicate_template,
    publish_version,
    save_draft_schema,
)
from apps.organizations.constants import MembershipRole


class VersioningTests(TestCase):
    def setUp(self):
        self.organization = make_organization()
        self.user, _ = make_staff(self.organization, role=MembershipRole.ADMIN)
        self.template = create_template(
            organization=self.organization,
            name="Weekly Health Check",
            created_by=self.user,
            schema=simple_schema(),
        )

    def test_creating_a_template_creates_version_one_as_a_draft(self):
        version = self.template.draft_version
        self.assertEqual(version.version, 1)
        self.assertEqual(version.status, FormVersionStatus.DRAFT)
        self.assertEqual(self.template.status, FormStatus.DRAFT)

    def test_publishing_freezes_the_version_and_publishes_the_template(self):
        version = publish_version(version=self.template.draft_version, published_by=self.user)
        self.template.refresh_from_db()
        self.assertEqual(version.status, FormVersionStatus.PUBLISHED)
        self.assertIsNotNone(version.published_at)
        self.assertEqual(self.template.status, FormStatus.PUBLISHED)
        self.assertIsNone(self.template.draft_version)

    def test_a_published_version_cannot_be_edited_through_the_service(self):
        version = publish_version(version=self.template.draft_version, published_by=self.user)
        with self.assertRaises(ConflictError):
            save_draft_schema(version=version, schema=simple_schema(), user=self.user)

    def test_a_published_version_cannot_be_edited_through_the_model(self):
        version = publish_version(version=self.template.draft_version, published_by=self.user)
        version.schema = {"sections": []}
        with self.assertRaises(PublishedVersionIsImmutable):
            version.save()

    def test_publishing_twice_is_rejected(self):
        version = publish_version(version=self.template.draft_version, published_by=self.user)
        with self.assertRaises(ConflictError):
            publish_version(version=version, published_by=self.user)

    def test_publishing_requires_at_least_one_question(self):
        empty = create_template(
            organization=self.organization,
            name="Empty",
            created_by=self.user,
            schema={"sections": [{"key": "s", "title": "S", "fields": []}]},
        )
        with self.assertRaises(FormValidationError):
            publish_version(version=empty.draft_version, published_by=self.user)

    def test_only_one_draft_may_exist_at_a_time(self):
        with self.assertRaises(ConflictError):
            create_draft_version(template=self.template, created_by=self.user)

    def test_new_draft_copies_the_published_schema_and_increments_the_number(self):
        publish_version(version=self.template.draft_version, published_by=self.user)
        draft = create_draft_version(template=self.template, created_by=self.user)
        self.assertEqual(draft.version, 2)
        self.assertEqual(draft.status, FormVersionStatus.DRAFT)
        self.assertEqual(
            [f["key"] for f in draft.schema["sections"][0]["fields"]],
            [f["key"] for f in self.template.current_version.schema["sections"][0]["fields"]],
        )

    def test_editing_a_new_draft_does_not_change_the_published_version(self):
        v1 = publish_version(version=self.template.draft_version, published_by=self.user)
        original = copy.deepcopy(v1.schema)

        draft = create_draft_version(template=self.template, created_by=self.user)
        changed = copy.deepcopy(draft.schema)
        changed["sections"][0]["fields"].append(
            {"key": "new_question", "type": "text", "label": "New question"}
        )
        save_draft_schema(version=draft, schema=changed, user=self.user)

        v1.refresh_from_db()
        self.assertEqual(v1.schema, original)
        self.assertNotEqual(draft.schema, original)

    def test_duplicating_a_form_creates_an_independent_draft(self):
        publish_version(version=self.template.draft_version, published_by=self.user)
        copy_template = duplicate_template(template=self.template, created_by=self.user)
        self.assertNotEqual(copy_template.id, self.template.id)
        self.assertEqual(copy_template.status, FormStatus.DRAFT)
        self.assertEqual(copy_template.draft_version.version, 1)

    def test_version_numbers_are_unique_per_template(self):
        publish_version(version=self.template.draft_version, published_by=self.user)
        with self.assertRaises(IntegrityError):
            FormVersion.objects.create(
                organization=self.organization,
                template=self.template,
                version=1,
                schema=simple_schema(),
            )


class FormAPITests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.admin, _ = make_staff(self.organization, role=MembershipRole.ADMIN)
        self.staff, _ = make_staff(self.organization, role=MembershipRole.STAFF)
        self.reviewer, _ = make_staff(self.organization, role=MembershipRole.REVIEWER)

    def test_field_type_registry_is_available_to_the_builder(self):
        response = self.client.get("/api/v1/form-field-types/")
        self.assertEqual(response.status_code, 200)
        types = {entry["type"] for entry in response.data["field_types"]}
        self.assertIn("yes_no", types)
        self.assertIn("multiselect", types)
        self.assertIn("equals", response.data["operators"])

    def test_staff_can_create_and_edit_a_draft(self):
        self.login(self.staff)
        created = self.client.post("/api/v1/forms/", {"name": "Intake Form"}, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        draft_id = created.data["draft_version"]["id"]

        updated = self.client.put(
            f"/api/v1/form-versions/{draft_id}/schema/",
            {"schema": simple_schema(), "change_note": "Initial questions"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["summary"]["questions"], 5)

    def test_staff_cannot_publish_but_admin_can(self):
        self.login(self.staff)
        created = self.client.post("/api/v1/forms/", {"name": "Publishable"}, format="json")
        form_id = created.data["id"]
        draft_id = created.data["draft_version"]["id"]
        self.client.put(
            f"/api/v1/form-versions/{draft_id}/schema/",
            {"schema": simple_schema()},
            format="json",
        )

        denied = self.client.post(f"/api/v1/forms/{form_id}/publish/", format="json")
        self.assertEqual(denied.status_code, 403)

        self.logout()
        self.login(self.admin)
        allowed = self.client.post(f"/api/v1/forms/{form_id}/publish/", format="json")
        self.assertEqual(allowed.status_code, 200, allowed.data)
        self.assertEqual(allowed.data["status"], "PUBLISHED")

    def test_reviewer_has_read_only_access_to_forms(self):
        self.login(self.reviewer)
        self.assertEqual(self.client.get("/api/v1/forms/").status_code, 200)
        self.assertEqual(
            self.client.post("/api/v1/forms/", {"name": "Nope"}, format="json").status_code,
            403,
        )

    def test_invalid_schema_returns_field_paths(self):
        self.login(self.admin)
        created = self.client.post("/api/v1/forms/", {"name": "Broken"}, format="json")
        draft_id = created.data["draft_version"]["id"]
        response = self.client.put(
            f"/api/v1/form-versions/{draft_id}/schema/",
            {
                "schema": {
                    "sections": [
                        {
                            "key": "s",
                            "title": "S",
                            "fields": [{"key": "bad", "type": "radio", "label": "Bad"}],
                        }
                    ]
                }
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("sections[0].fields[0].options", response.data["error"]["fields"])

    def test_publishing_a_second_version_keeps_the_first_intact(self):
        self.login(self.admin)
        created = self.client.post("/api/v1/forms/", {"name": "Versioned"}, format="json")
        form_id = created.data["id"]
        draft_id = created.data["draft_version"]["id"]
        self.client.put(
            f"/api/v1/form-versions/{draft_id}/schema/", {"schema": simple_schema()}, format="json"
        )
        v1 = self.client.post(f"/api/v1/forms/{form_id}/publish/", format="json").data

        new_draft = self.client.post(f"/api/v1/forms/{form_id}/versions/", {}, format="json")
        self.assertEqual(new_draft.status_code, 201, new_draft.data)
        changed = copy.deepcopy(new_draft.data["schema"])
        changed["sections"][0]["fields"].append({"key": "extra", "type": "text", "label": "Extra"})
        self.client.put(
            f"/api/v1/form-versions/{new_draft.data['id']}/schema/",
            {"schema": changed},
            format="json",
        )
        v2 = self.client.post(f"/api/v1/forms/{form_id}/publish/", format="json").data

        self.assertEqual(v2["version"], 2)
        fetched_v1 = self.client.get(f"/api/v1/form-versions/{v1['id']}/").data
        self.assertEqual(fetched_v1["schema"], v1["schema"])
        self.assertNotIn("extra", [f["key"] for f in fetched_v1["schema"]["sections"][0]["fields"]])
