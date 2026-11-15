from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import authenticate
from django.core import mail, signing
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.organizations.models import Organization
from .models import CustomUser
from .services import verification_token


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   PUBLIC_BASE_URL="https://support.example.com")
class OrganizationSignupAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.default_format = "json"
        self.data = {
            "organization_name": "Alpha", "first_name": "Alex", "last_name": "Smith",
            "email": "owner@EXAMPLE.COM", "password1": "Strong-pass-927!",
            "password2": "Strong-pass-927!",
        }

    def signup(self):
        response = self.client.post(reverse("accounts:signup"), self.data)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertNotIn("password", str(response.data))
        self.assertNotIn("sessionid", response.cookies)
        return CustomUser.objects.get(email="owner@example.com")

    def emailed_token(self):
        url = next(line for line in mail.outbox[-1].body.splitlines() if line.startswith("https://"))
        return parse_qs(urlsplit(url).query)["token"][0]

    def confirm(self, token):
        return self.client.post(reverse("accounts:verify-email"), {"token": token})

    def test_signup_creates_unverified_admin_without_subscription_and_sends_trusted_link(self):
        user = self.signup()
        self.assertFalse(user.is_active)
        self.assertTrue(user.organization.is_active)
        self.assertFalse(hasattr(user.organization, "subscription"))
        self.assertEqual(user.organization.name, "Alpha")
        self.assertEqual(user.role, CustomUser.Role.ADMIN)
        self.assertEqual(user.account_type, CustomUser.AccountType.ORGANIZATION)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password(self.data["password1"]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [user.email])
        self.assertIn("https://support.example.com/api/accounts/verify-email/", mail.outbox[0].body)
        self.assertIsNone(authenticate(email=user.email, password=self.data["password1"]))

    def test_get_does_not_activate_and_post_activates_once(self):
        user = self.signup()
        token = self.emailed_token()
        response = self.client.get(reverse("accounts:verify-email"), {"token": token})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        response = self.confirm(token)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sessionid", response.cookies)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.organization.is_active)
        self.assertIsNotNone(user.email_verified_at)
        self.assertEqual(authenticate(email=user.email, password=self.data["password1"]), user)
        self.assertEqual(self.confirm(token).status_code, 400)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)

    def test_privilege_and_organization_injection_rejected(self):
        for field, value in {
            "account_type": "internal", "is_staff": True, "is_superuser": True,
            "role": "agent", "organization": 1, "is_active": True,
            "email_verified_at": "2026-11-13", "groups": [1], "user_permissions": [1],
        }.items():
            with self.subTest(field=field):
                response = self.client.post(reverse("accounts:signup"), {**self.data, field: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)
                self.assertFalse(CustomUser.objects.exists())
                self.assertFalse(Organization.objects.exists())

    def test_email_confirmation_preserves_existing_organization_state(self):
        user = self.signup()
        Organization.objects.filter(pk=user.organization_id).update(is_active=False)
        self.assertEqual(self.confirm(self.emailed_token()).status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertFalse(user.organization.is_active)

    def test_required_company_name_password_rules_and_matching(self):
        for changes in ({"organization_name": "   "}, {"password1": "123", "password2": "123"},
                        {"password2": "different"}, {"first_name": ""}, {"email": "invalid"}):
            with self.subTest(changes=changes):
                response = self.client.post(reverse("accounts:signup"), {**self.data, **changes})
                self.assertEqual(response.status_code, 400)
                self.assertFalse(CustomUser.objects.exists())
                self.assertFalse(Organization.objects.exists())

    def test_duplicate_email_does_not_create_another_organization(self):
        self.signup()
        response = self.client.post(reverse("accounts:signup"), {**self.data, "email": "OWNER@example.com"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)
        self.assertEqual(Organization.objects.count(), 1)

    def test_same_company_name_does_not_join_existing_tenant(self):
        original = Organization.objects.create(name="Alpha", is_active=True)
        self.assertNotEqual(self.signup().organization_id, original.pk)

    def test_delivery_failure_rolls_back_user_and_company(self):
        with patch("apps.accounts.services.send_mail", side_effect=OSError("Mail unavailable")):
            with self.assertLogs("apps.accounts.views", level="ERROR"):
                response = self.client.post(reverse("accounts:signup"), self.data)
        self.assertEqual(response.status_code, 503)
        self.assertFalse(CustomUser.objects.exists())
        self.assertFalse(Organization.objects.exists())

    def test_invalid_expired_and_wrong_purpose_tokens_cannot_activate(self):
        user = self.signup()
        token = self.emailed_token()
        for value in (token + "x", signing.dumps({"user_id": user.pk, "email": user.email}, salt="other")):
            self.assertEqual(self.confirm(value).status_code, 400)
        with override_settings(EMAIL_VERIFICATION_TIMEOUT=-1):
            self.assertEqual(self.confirm(token).status_code, 400)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(user.organization.is_active)

    def test_token_bound_to_email_and_cannot_activate_internal_account(self):
        user = self.signup()
        token = self.emailed_token()
        user.email = "changed@example.com"
        user.save()
        self.assertEqual(self.confirm(token).status_code, 400)
        owner = CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")
        self.assertEqual(self.confirm(verification_token(owner)).status_code, 400)

    def test_resend_generic_for_missing_existing_and_verified_emails(self):
        user = self.signup()
        token = self.emailed_token()
        responses = [self.client.post(reverse("accounts:resend-verification"), {"email": email})
                     for email in ("missing@example.com", user.email)]
        self.assertEqual(responses[0].status_code, 202)
        self.assertEqual(responses[0].data, responses[1].data)
        self.assertEqual(len(mail.outbox), 2)
        self.confirm(token)
        cache.clear()
        self.assertEqual(self.client.post(reverse("accounts:resend-verification"), {"email": user.email}).status_code, 202)
        self.assertEqual(len(mail.outbox), 2)

    def test_resend_cooldown_and_signup_ip_limit(self):
        user = self.signup()
        for _ in range(3):
            self.client.post(reverse("accounts:resend-verification"), {"email": user.email})
        self.assertEqual(len(mail.outbox), 2)
        for _ in range(9):
            self.client.post(reverse("accounts:signup"), {})
        response = self.client.post(reverse("accounts:signup"), self.data)
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)

    def test_json_only_and_methods_and_invalid_bodies(self):
        for name in ("signup", "resend-verification"):
            self.assertEqual(self.client.get(reverse("accounts:" + name)).status_code, 405)
        self.assertEqual(self.client.post(reverse("accounts:signup"), self.data, format="multipart").status_code, 415)
        self.assertEqual(self.client.post(reverse("accounts:signup"), [], format="json").status_code, 400)
        self.assertEqual(self.client.post(reverse("accounts:signup"), "{", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(reverse("accounts:verify-email"), {}).status_code, 400)

    def test_spoofed_proxy_header_cannot_bypass_throttle(self):
        for number in range(10):
            self.client.post(reverse("accounts:signup"), {}, HTTP_X_FORWARDED_FOR=f"192.0.2.{number}")
        self.assertEqual(self.client.post(reverse("accounts:signup"), {}, HTTP_X_FORWARDED_FOR="192.0.2.99").status_code, 429)

    def test_verification_rejects_extra_fields(self):
        user = self.signup()
        response = self.client.post(reverse("accounts:verify-email"), {"token": self.emailed_token(), "is_staff": True})
        self.assertEqual(response.status_code, 400)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
