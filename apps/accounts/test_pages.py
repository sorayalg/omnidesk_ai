from django.test import TestCase
from django.urls import reverse

from .models import CustomUser
from apps.organizations.models import Organization
from django.utils import timezone


class AccountPageTests(TestCase):
    def test_public_login_renders_api_endpoints_and_assets(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:csrf"))
        self.assertContains(response, "accounts/account.js")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(response, 'lang="en" dir="ltr"')
        self.assertContains(response, "Sign in to your account")
        self.assertContains(response, 'method="post"')
        self.assertContains(response, reverse("javascript-catalog"))
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("script-src 'self'", response["Content-Security-Policy"])
        self.assertIn("form-action 'self'", response["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])

    def test_unsupported_language_keeps_english_default(self):
        response = self.client.get(reverse("login"), HTTP_ACCEPT_LANGUAGE="fa")
        self.assertContains(response, 'lang="en" dir="ltr"')
        self.assertContains(response, "Sign in to your account")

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
