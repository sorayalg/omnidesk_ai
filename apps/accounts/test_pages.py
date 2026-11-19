from django.test import TestCase
from django.urls import reverse

from .models import CustomUser
from apps.organizations.models import Organization
from django.utils import timezone
from pathlib import Path
from tempfile import TemporaryDirectory


class AccountPageTests(TestCase):
    def test_missing_build_returns_safe_error(self):
        with TemporaryDirectory() as directory:
            with self.settings(FRONTEND_BUILD_DIR=Path(directory)):
                response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "Frontend assets are unavailable", status_code=503)
        self.assertNotContains(response, directory, status_code=503)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("script-src 'self'", response["Content-Security-Policy"])

    def test_public_login_renders_api_endpoints_and_assets(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:csrf"))
        self.assertContains(response, "accounts/frontend/assets/main-")
        self.assertContains(response, "accounts/images/omnidesk-logo.png")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(response, 'lang="en" dir="ltr"')
        self.assertContains(response, "Sign in | OmniDesk")
        self.assertContains(response, 'type="module"')
        self.assertEqual(response.context["app_config"]["page"], "login")
        self.assertNotContains(response, "accounts/account.js")
        self.assertContains(response, reverse("javascript-catalog"))
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("script-src 'self'", response["Content-Security-Policy"])
        self.assertIn("form-action 'self'", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])

    def test_unsupported_language_keeps_english_default(self):
        response = self.client.get(reverse("login"), HTTP_ACCEPT_LANGUAGE="fa")
        self.assertContains(response, 'lang="en" dir="ltr"')
        self.assertContains(response, "Sign in | OmniDesk")

    def test_javascript_translation_catalog_is_available(self):
        response = self.client.get(reverse("javascript-catalog"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response["Content-Type"])
        self.assertContains(response, "gettext")

    def test_anonymous_workspace_redirects_to_login(self):
        self.assertRedirects(self.client.get(reverse("workspace")), reverse("login"))

    def test_authenticated_workspace_and_login_redirect(self):
        organization = Organization.objects.create(name="Example")
        user = CustomUser.objects.create_user(
            "member@example.com", organization=organization, role="agent",
            is_active=True, email_verified_at=timezone.now(),
        )
        self.client.force_login(user)
        response = self.client.get(reverse("workspace"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("accounts:me"))
        self.assertContains(response, reverse("accounts:logout"))
        self.assertIn("no-store", response["Cache-Control"])
        self.assertRedirects(self.client.get(reverse("login")), reverse("workspace"))


class AdminDashboardPageTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Example", is_active=True)
        self.admin = CustomUser.objects.create_user(
            "admin@example.com", organization=self.organization, role="admin",
            is_active=True, email_verified_at=timezone.now(),
        )

    def test_dashboard_requires_authentication(self):
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("login"))

    def test_admin_is_routed_to_dashboard_with_invitation_api_and_security_headers(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("workspace")), reverse("dashboard"))
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("invitations:list-create"))
        self.assertContains(response, "accounts/frontend/assets/main-")
        self.assertContains(response, "accounts/images/omnidesk-logo.png")
        self.assertEqual(response.context["app_config"]["page"], "dashboard")
        self.assertEqual(response.context["app_config"]["urls"]["members"], reverse("accounts:members"))
        self.assertContains(response, "Admin dashboard | OmniDesk")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])

    def test_agent_and_manager_cannot_open_dashboard(self):
        for role in ("agent", "manager"):
            self.admin.role = role
            self.admin.save(update_fields=["role"])
            self.client.force_login(self.admin)
            self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)
            self.assertEqual(self.client.get(reverse("workspace")).status_code, 200)

    def test_internal_superuser_cannot_open_organization_dashboard(self):
        internal = CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")
        self.client.force_login(internal)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)

    def test_admin_can_view_status_when_organization_is_inactive_or_unsubscribed(self):
        self.organization.is_active = False
        self.organization.save(update_fields=["is_active"])
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("invitations:list-create")).status_code, 403)
