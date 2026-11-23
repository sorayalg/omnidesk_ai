from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import CustomUser


class SessionAccountAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.password = "Strong-pass-927!"
        self.user = CustomUser.objects.create_user(
            "owner@example.com", self.password, organization=self.organization,
            role=CustomUser.Role.ADMIN, is_active=True, email_verified_at=timezone.now(),
        )

    def csrf(self):
        response = self.client.get(reverse("accounts:csrf"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        return response.data["csrf_token"]

    def login(self, **changes):
        return self.client.post(
            reverse("accounts:login"),
            {"email": "OWNER@EXAMPLE.COM", "password": self.password, **changes},
            format="json", HTTP_X_CSRFTOKEN=self.csrf(),
        )

    def test_login_without_subscription_and_logout_invalidates_session(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn("sessionid", response.cookies)
        session_key = self.client.cookies["sessionid"].value
        account = self.client.get(reverse("accounts:me"))
        self.assertEqual(account.status_code, 200)
        self.assertEqual(account["Cache-Control"], "no-store")
        self.assertEqual(account.data["email"], self.user.email)
        self.assertIsNone(account.data["subscription"])
        self.assertFalse(account.data["can_access_workspace"])
        self.assertNotIn("password", account.data)
        self.assertEqual(self.client.post(reverse("accounts:logout"), format="json").status_code, 403)
        response = self.client.post(
            reverse("accounts:logout"), format="json", HTTP_X_CSRFTOKEN=response.data["csrf_token"],
        )
        self.assertEqual(response.status_code, 204)
        self.client.cookies["sessionid"] = session_key
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 403)

    def test_login_requires_csrf_even_for_anonymous_request(self):
        self.assertEqual(self.client.post(reverse("accounts:login"), {
            "email": self.user.email, "password": self.password,
        }, format="json").status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 403)

    def test_oversized_password_is_rejected_before_authentication(self):
        from unittest.mock import patch

        with patch("apps.accounts.views.authenticate") as authenticate:
            response = self.login(password="x" * 1025)
        self.assertEqual(response.status_code, 400)
        authenticate.assert_not_called()

    def test_wrong_missing_inactive_and_unverified_accounts_have_generic_error(self):
        responses = [self.login(password="wrong"), self.login(email="missing@example.com")]
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        responses.append(self.login())
        self.user.email_verified_at = None
        self.user.save(update_fields=["is_active", "email_verified_at"])
        responses.append(self.login())
        for response in responses:
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data, {"detail": "Invalid email or password."})

    def test_me_uses_session_organization_and_reports_current_entitlement(self):
        other = Organization.objects.create(name="Beta", is_active=True)
        Subscription.objects.create(
            organization=other, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1),
        )
        self.assertEqual(self.login().status_code, 200)
        response = self.client.get(reverse("accounts:me"), {"organization": other.pk})
        self.assertEqual(response.data["organization"]["name"], "Alpha")
        self.assertFalse(response.data["can_access_workspace"])
        subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1),
        )
        self.assertTrue(self.client.get(reverse("accounts:me")).data["can_access_workspace"])
        subscription.ends_at = timezone.now()
        subscription.save(update_fields=["ends_at"])
        response = self.client.get(reverse("accounts:me"))
        self.assertFalse(response.data["subscription"]["is_valid"])
        self.assertFalse(response.data["can_access_workspace"])

    def test_suspended_organization_can_access_account_but_not_workspace(self):
        self.organization.is_active = False
        self.organization.save(update_fields=["is_active"])
        self.assertEqual(self.login().status_code, 200)
        response = self.client.get(reverse("accounts:me"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["can_access_workspace"])

    def test_login_throttle_and_rejected_privilege_fields(self):
        self.assertEqual(self.login(role="admin").status_code, 400)
        for _ in range(9):
            self.assertEqual(self.login(password="wrong").status_code, 400)
        self.assertEqual(self.login().status_code, 429)

    def test_anonymous_access_and_safe_methods(self):
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:login")).status_code, 405)
        self.login()
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 200)

    def test_login_rotates_existing_session_and_rejects_old_csrf_token(self):
        session = self.client.session
        session["marker"] = "existing-session"
        session.save()
        old_key = session.session_key
        old_token = self.csrf()
        response = self.client.post(reverse("accounts:login"), {
            "email": self.user.email, "password": self.password,
        }, format="json", HTTP_X_CSRFTOKEN=old_token)
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(self.client.cookies["sessionid"].value, old_key)
        self.assertEqual(self.client.post(
            reverse("accounts:logout"), format="json", HTTP_X_CSRFTOKEN=old_token,
        ).status_code, 403)

    def test_login_rejects_untrusted_origin_and_internal_accounts(self):
        response = self.client.post(reverse("accounts:login"), {
            "email": self.user.email, "password": self.password,
        }, format="json", HTTP_X_CSRFTOKEN=self.csrf(), HTTP_ORIGIN="https://untrusted.example")
        self.assertEqual(response.status_code, 403)
        internal = CustomUser.objects.create_superuser("internal@example.com", self.password)
        self.assertEqual(self.login(email=internal.email).status_code, 400)
