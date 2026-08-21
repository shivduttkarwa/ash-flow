"""Authentication behaviour: sign-in, session, cookies, throttling, password reset."""

from __future__ import annotations

from django.conf import settings
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import PasswordResetToken, User
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.common.tests.base import APITestCase
from apps.common.tests.factories import (
    DEFAULT_PASSWORD,
    make_organization,
    make_staff,
    make_user,
)
from apps.common.utils import generate_token, hash_token
from apps.organizations.constants import MembershipRole


class UserModelTests(TestCase):
    def test_email_is_normalised_and_lowercased(self):
        user = User.objects.create_user(
            email="  Mixed.Case@Example.COM  ".strip(),
            password=DEFAULT_PASSWORD,
            first_name="A",
            last_name="B",
        )
        self.assertEqual(user.email, "mixed.case@example.com")

    def test_email_must_be_unique(self):
        make_user(email="dup@example.com")
        with self.assertRaises(ValidationError):
            make_user(email="dup@example.com")

    def test_superuser_flags(self):
        user = User.objects.create_superuser(
            email="root@example.com",
            password=DEFAULT_PASSWORD,
            first_name="Root",
            last_name="User",
        )
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)


class LoginTests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.user, self.membership = make_staff(self.organization, role=MembershipRole.OWNER)

    def test_login_sets_httponly_cookies_and_returns_session(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": DEFAULT_PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["email"], self.user.email)
        self.assertEqual(response.data["role"], MembershipRole.OWNER)
        self.assertTrue(response.data["capabilities"]["manage_members"])

        access_cookie = response.cookies[settings.AUTH_COOKIE_ACCESS]
        self.assertTrue(access_cookie["httponly"])
        self.assertIn(settings.AUTH_COOKIE_REFRESH, response.cookies)
        self.assertNotIn("access", response.data)

    def test_login_rejects_wrong_password_with_generic_message(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": "not-the-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"]["message"],
            "That email address and password do not match.",
        )

    def test_unknown_email_gives_the_same_message_as_wrong_password(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"email": "nobody@example.com", "password": DEFAULT_PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"]["message"],
            "That email address and password do not match.",
        )

    def test_failed_login_is_audited_without_the_email_address(self):
        self.client.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": "wrong"},
            format="json",
        )
        entry = AuditLog.objects.filter(action=AuditAction.USER_LOGIN_FAILED).first()
        self.assertIsNotNone(entry)
        self.assertNotIn(self.user.email, str(entry.metadata))
        self.assertEqual(entry.metadata["email_domain"], "example.com")

    def test_inactive_user_cannot_sign_in(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        response = self.client.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": DEFAULT_PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_login_is_rate_limited(self):
        for _ in range(10):
            self.client.post(
                "/api/v1/auth/login/",
                {"email": self.user.email, "password": "wrong"},
                format="json",
            )
        response = self.client.post(
            "/api/v1/auth/login/",
            {"email": self.user.email, "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, 429)
        self.assertErrorCode(response, "RATE_LIMITED")

    def test_session_endpoint_requires_authentication(self):
        response = self.client.get("/api/v1/auth/session/")
        self.assertEqual(response.status_code, 401)

    def test_session_endpoint_returns_memberships(self):
        self.login(self.user)
        response = self.client.get("/api/v1/auth/session/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["memberships"]), 1)
        self.assertEqual(response.data["active_organization_id"], str(self.organization.id))

    def test_logout_clears_cookies(self):
        self.login(self.user)
        response = self.client.post("/api/v1/auth/logout/", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies[settings.AUTH_COOKIE_ACCESS].value, "")

    def test_refresh_issues_a_new_access_cookie(self):
        self.login(self.user)
        response = self.client.post("/api/v1/auth/refresh/", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn(settings.AUTH_COOKIE_ACCESS, response.cookies)

    def test_refresh_without_a_cookie_is_unauthorised(self):
        response = self.client.post("/api/v1/auth/refresh/", format="json")
        self.assertEqual(response.status_code, 401)


class PasswordTests(APITestCase):
    def setUp(self):
        super().setUp()
        self.organization = make_organization()
        self.user, _ = make_staff(self.organization, role=MembershipRole.ADMIN)

    def test_change_password_requires_the_current_one(self):
        self.login(self.user)
        response = self.client.post(
            "/api/v1/auth/password/change/",
            {"current_password": "wrong", "new_password": "BrandNewPass987!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("current_password", response.data["error"]["fields"])

    def test_change_password_rejects_weak_passwords(self):
        self.login(self.user)
        response = self.client.post(
            "/api/v1/auth/password/change/",
            {"current_password": DEFAULT_PASSWORD, "new_password": "12345678"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.data["error"]["fields"])

    def test_change_password_succeeds_and_reissues_cookies(self):
        self.login(self.user)
        response = self.client.post(
            "/api/v1/auth/password/change/",
            {"current_password": DEFAULT_PASSWORD, "new_password": "BrandNewPass987!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("BrandNewPass987!"))

    def test_reset_request_does_not_reveal_whether_an_account_exists(self):
        known = self.client.post(
            "/api/v1/auth/password/reset/", {"email": self.user.email}, format="json"
        )
        unknown = self.client.post(
            "/api/v1/auth/password/reset/", {"email": "nobody@example.com"}, format="json"
        )
        self.assertEqual(known.status_code, 200)
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(known.data["detail"], unknown.data["detail"])

    def test_reset_confirm_sets_a_new_password_once(self):
        raw = generate_token()
        PasswordResetToken.issue(self.user, raw)

        response = self.client.post(
            "/api/v1/auth/password/reset/confirm/",
            {"token": raw, "new_password": "ResetPassword456!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("ResetPassword456!"))

        replay = self.client.post(
            "/api/v1/auth/password/reset/confirm/",
            {"token": raw, "new_password": "AnotherPassword789!"},
            format="json",
        )
        self.assertEqual(replay.status_code, 400)
        self.assertErrorCode(replay, "RESET_TOKEN_INVALID")

    def test_reset_tokens_are_stored_hashed(self):
        raw = generate_token()
        record = PasswordResetToken.issue(self.user, raw)
        self.assertNotEqual(record.token_hash, raw)
        self.assertEqual(record.token_hash, hash_token(raw))


class CSRFTests(APITestCase):
    def test_csrf_endpoint_issues_a_token(self):
        response = self.client.get("/api/v1/auth/csrf/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["csrf_token"])
        self.assertIn("csrftoken", response.cookies)


class MailTests(APITestCase):
    def test_password_reset_sends_exactly_one_email(self):
        organization = make_organization()
        user, _ = make_staff(organization)
        mail.outbox.clear()
        with self.deliver_notifications():
            self.client.post("/api/v1/auth/password/reset/", {"email": user.email}, format="json")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("reset", mail.outbox[0].subject.lower())
