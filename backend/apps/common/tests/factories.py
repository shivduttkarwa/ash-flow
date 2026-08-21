"""Test factories.

Plain functions rather than a factory library: the object graph here is small and being
explicit about tenant ownership in tests is the point.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.assignments.models import FormAssignment
from apps.forms.models import FormTemplate, FormVersion
from apps.forms.services import create_template, publish_version
from apps.organizations.constants import MembershipRole, MembershipStatus
from apps.organizations.models import Membership, Organization
from apps.patients.models import Patient, PatientAccess
from apps.patients.services import create_access, create_patient

User = get_user_model()

DEFAULT_PASSWORD = "TestPassword123!"  # noqa: S105 - test fixture

_counter = {"value": 0}


def unique(prefix: str = "") -> str:
    _counter["value"] += 1
    return f"{prefix}{_counter['value']:05d}"


def make_user(email: str | None = None, **extra) -> Any:
    return User.objects.create_user(
        email=email or f"user{unique()}@example.com",
        password=extra.pop("password", DEFAULT_PASSWORD),
        first_name=extra.pop("first_name", "Test"),
        last_name=extra.pop("last_name", "User"),
        **extra,
    )


def make_organization(name: str | None = None, **extra) -> Organization:
    label = name or f"Clinic {unique()}"
    return Organization.objects.create(
        name=label,
        slug=f"clinic-{unique()}",
        timezone=extra.pop("timezone", "Australia/Melbourne"),
        **extra,
    )


def make_membership(organization, user, role=MembershipRole.STAFF) -> Membership:
    return Membership.objects.create(
        organization=organization, user=user, role=role, status=MembershipStatus.ACTIVE
    )


def make_staff(organization, role=MembershipRole.STAFF, **extra) -> tuple[Any, Membership]:
    user = make_user(**extra)
    return user, make_membership(organization, user, role)


def make_patient(organization, **extra) -> Patient:
    payload = {
        "first_name": extra.pop("first_name", "Pat"),
        "last_name": extra.pop("last_name", f"Patient{unique()}"),
        "email": extra.pop("email", f"patient{unique()}@example.com"),
        "phone": extra.pop("phone", "+61 400 000 000"),
        "date_of_birth": extra.pop("date_of_birth", date(1980, 1, 1)),
        **extra,
    }
    return create_patient(organization=organization, data=payload)


def make_access(patient, **extra) -> tuple[PatientAccess, str]:
    return create_access(patient=patient, send_invitation=False, **extra)


def simple_schema(required: bool = True) -> dict[str, Any]:
    """A small but representative form: a number, a choice, and a conditional follow-up."""
    return {
        "sections": [
            {
                "key": "vitals",
                "title": "Vitals",
                "description": "",
                "fields": [
                    {
                        "key": "weight",
                        "type": "decimal",
                        "label": "Weight",
                        "unit": "kg",
                        "required": required,
                        "validation": {"min": 20, "max": 300},
                    },
                    {
                        "key": "blood_pressure",
                        "type": "text",
                        "label": "Blood pressure",
                        "required": required,
                        "validation": {"pattern": r"^\d{2,3}/\d{2,3}$"},
                    },
                    {
                        "key": "feeling",
                        "type": "radio",
                        "label": "How do you feel?",
                        "required": required,
                        "options": [
                            {"value": "good", "label": "Good"},
                            {"value": "poor", "label": "Poor"},
                        ],
                    },
                    {
                        "key": "taking_medication",
                        "type": "yes_no",
                        "label": "Taking medication?",
                        "required": required,
                    },
                    {
                        "key": "medication_name",
                        "type": "text",
                        "label": "Medication name",
                        "required": True,
                        "visibility": {
                            "match": "all",
                            "conditions": [
                                {
                                    "field": "taking_medication",
                                    "operator": "equals",
                                    "value": True,
                                }
                            ],
                        },
                    },
                ],
            }
        ]
    }


def make_form(organization, name: str | None = None, schema=None, publish=True, created_by=None):
    template = create_template(
        organization=organization,
        name=name or f"Form {unique()}",
        created_by=created_by,
        schema=schema or simple_schema(),
    )
    if publish:
        publish_version(version=template.draft_version, published_by=created_by)
        template.refresh_from_db()
    return template


def make_assignment(organization, patient, version: FormVersion, **extra) -> FormAssignment:
    from apps.assignments.services import create_assignment

    return create_assignment(
        organization=organization,
        patient=patient,
        form_version=version,
        due_at=extra.pop("due_at", timezone.now() + timedelta(days=3)),
        send_notification=extra.pop("send_notification", False),
        allow_duplicate=extra.pop("allow_duplicate", True),
        **extra,
    )


def full_answers() -> dict[str, Any]:
    return {
        "weight": 72.5,
        "blood_pressure": "130/85",
        "feeling": "good",
        "taking_medication": True,
        "medication_name": "Perindopril",
    }


def build_world(role=MembershipRole.ADMIN) -> dict[str, Any]:
    """One organization with a staff user, a patient and a published form."""
    organization = make_organization()
    user, membership = make_staff(organization, role=role)
    patient = make_patient(organization)
    template = make_form(organization, created_by=user)
    return {
        "organization": organization,
        "user": user,
        "membership": membership,
        "patient": patient,
        "template": template,
        "version": template.current_version,
    }


def form_template_for(organization) -> FormTemplate:
    return make_form(organization)
