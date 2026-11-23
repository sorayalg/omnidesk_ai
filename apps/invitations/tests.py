from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import PermissionDenied, ValidationError
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import CustomUser
from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import Invitation
from .services import accept_invitation, cancel_invitation, create_invitation, invitation_for_token


class InvitationAcceptanceTests(TestCase):
    def setUp(self):
        InvitationTests.setUp(self)
        self.invitation, token = create_invitation(actor=self.admin, email="member@example.com", role="manager")
        self.data = {"token": token, "first_name": "New", "last_name": "Member", "password": "Unique-strong-827!"}

    def test_public_acceptance_creates_bound_verified_account_without_session(self):
        client = APIClient()
        response = client.post(reverse("invitations:accept"), self.data, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = CustomUser.objects.get(email=self.invitation.email)
        self.assertEqual((user.organization_id, user.role), (self.organization.pk, "manager"))
        self.assertTrue(user.is_active)
        self.assertIsNotNone(user.email_verified_at)
        self.assertTrue(user.check_password(self.data["password"]))
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertNotIn("_auth_user_id", client.session)
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.status, Invitation.Status.ACCEPTED)
        with self.assertRaises(ValidationError):
            accept_invitation(**self.data)
        cancel_invitation(actor=self.admin, invitation_id=self.invitation.pk)
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.status, Invitation.Status.ACCEPTED)

    def test_invalid_password_and_existing_account_leave_invitation_pending(self):
        with self.assertRaises(ValidationError):
            accept_invitation(**{**self.data, "password": "123"})
        self.assertFalse(CustomUser.objects.filter(email=self.invitation.email).exists())
        CustomUser.objects.create_user(self.invitation.email, organization=self.organization, role="agent")
        with self.assertRaises(ValidationError):
            accept_invitation(**self.data)
        self.invitation.refresh_from_db()
        self.assertEqual(self.invitation.status, Invitation.Status.PENDING)

    def test_expired_canceled_and_ineligible_organization_are_rejected(self):
        with patch("apps.invitations.services.timezone.now", return_value=self.invitation.expires_at):
            with self.assertRaises(ValidationError):
                accept_invitation(**self.data)
        self.organization.is_active = False
        self.organization.save()
        with self.assertRaises(ValidationError):
            accept_invitation(**self.data)
        self.organization.is_active = True
        self.organization.save()
        self.subscription.status = Subscription.Status.CANCELED
        self.subscription.save()
        with self.assertRaises(ValidationError):
            accept_invitation(**self.data)
        self.invitation.status = Invitation.Status.CANCELED
        self.invitation.save()
        with self.assertRaises(ValidationError):
            accept_invitation(**self.data)
        self.assertFalse(CustomUser.objects.filter(email=self.invitation.email).exists())

    def test_api_rejects_invalid_token_and_client_supplied_privileges(self):
        client = APIClient()
        for changes in ({"token": "invalid"}, {"role": "admin"}, {"email": "other@example.com"}, {"organization": self.organization.pk}):
            response = client.post(reverse("invitations:accept"), {**self.data, **changes}, format="json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(CustomUser.objects.filter(email=self.invitation.email).exists())


class InvitationAPITests(TestCase):
    def setUp(self):
        InvitationTests.setUp(self)
        self.client = APIClient()
        self.client.force_login(self.admin)
        self.url = reverse("invitations:list-create")
        self.payload = {"email": " Agent@EXAMPLE.COM ", "role": "agent"}

    def cancel_url(self, pk):
        return reverse("invitations:cancel", args=[pk])

    @override_settings(PUBLIC_BASE_URL="https://omnidesk.example/", DEFAULT_FROM_EMAIL="invites@omnidesk.example")
    def test_creation_emails_safe_preview_link_and_expiry(self):
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["agent@example.com"])
        self.assertEqual(message.from_email, "invites@omnidesk.example")
        self.assertIn(self.organization.name, message.body)
        self.assertIn(self.admin.get_full_name().strip() or self.admin.email, message.body)
        invitation = Invitation.objects.get(pk=response.data["id"])
        self.assertIn(invitation.expires_at.isoformat(), message.body)
        url = next(word for word in message.body.split() if word.startswith("https://"))
        parsed = urlsplit(url)
        self.assertEqual(parsed.netloc, "omnidesk.example")
        self.assertEqual(parse_qs(parsed.query)["token"], [response.data["token"]])
        public_client = APIClient()
        self.assertEqual(parsed.path, reverse("invitation-page"))
        preview = public_client.get(reverse("invitations:accept") + "?" + parsed.query)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview["Cache-Control"], "no-store")
        self.assertEqual(preview["Referrer-Policy"], "no-referrer")
        self.assertNotIn("token", preview.data)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, Invitation.Status.PENDING)
        self.assertEqual(public_client.get(reverse("invitations:accept"), {"token": "invalid"}).status_code, 400)

    def test_delivery_failure_rolls_back_invitation_and_allows_retry(self):
        for outcome in ({"side_effect": RuntimeError("private SMTP details")}, {"return_value": 0}):
            with patch("apps.invitations.services.send_mail", **outcome):
                response = self.client.post(self.url, self.payload, format="json")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private", str(response.data))
            self.assertFalse(Invitation.objects.exists())
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 201)

    def test_email_invitation_acceptance_and_session_login(self):
        admin_client = APIClient(enforce_csrf_checks=True)
        admin_client.force_login(self.admin)
        csrf = admin_client.get(reverse("accounts:csrf")).data["csrf_token"]
        created = admin_client.post(self.url, self.payload, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(created.status_code, 201, created.data)
        link = next(word for word in mail.outbox[-1].body.split() if word.startswith("http"))
        parsed = urlsplit(link)
        token = parse_qs(parsed.query)["token"][0]
        member = APIClient(enforce_csrf_checks=True)
        preview = member.get(reverse("invitations:accept") + "?" + parsed.query)
        self.assertEqual(preview.status_code, 200, preview.data)
        payload = {"token": token, "first_name": "New", "last_name": "Agent", "password": "Unique-strong-827!"}
        accepted = member.post(reverse("invitations:accept"), payload, format="json")
        self.assertEqual(accepted.status_code, 201, accepted.data)
        self.assertNotIn("_auth_user_id", member.session)
        self.assertEqual(member.post(reverse("invitations:accept"), payload, format="json").status_code, 400)
        credentials = {"email": "agent@example.com", "password": payload["password"]}
        self.assertEqual(member.post(reverse("accounts:login"), credentials, format="json").status_code, 403)
        csrf = member.get(reverse("accounts:csrf")).data["csrf_token"]
        logged_in = member.post(reverse("accounts:login"), credentials, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(logged_in.status_code, 200, logged_in.data)
        account = member.get(reverse("accounts:me"))
        self.assertEqual(account.status_code, 200, account.data)
        self.assertEqual(account.data["email"], credentials["email"])
        self.assertEqual(account.data["role"], "agent")
        self.assertEqual(account.data["organization"]["id"], str(self.organization.public_id))
        self.assertTrue(account.data["can_access_workspace"])
        self.assertEqual(member.get(self.url).status_code, 403)
        logged_out = member.post(reverse("accounts:logout"), {}, format="json", HTTP_X_CSRFTOKEN=logged_in.data["csrf_token"])
        self.assertEqual(logged_out.status_code, 204)
        self.assertEqual(member.get(reverse("accounts:me")).status_code, 403)

    def test_create_list_and_idempotent_cancel(self):
        response = self.client.post(self.url, self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response["Cache-Control"], "no-store")
        invitation = invitation_for_token(response.data["token"])
        self.assertEqual(invitation.organization, self.organization)
        self.assertEqual(response.data["email"], "agent@example.com")
        listing = self.client.get(self.url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        self.assertNotIn("token", listing.data["results"][0])
        self.assertNotIn("token_hash", listing.data["results"][0])
        for _ in range(2):
            canceled = self.client.post(self.cancel_url(invitation.pk), {}, format="json")
            self.assertEqual(canceled.status_code, 200)
            self.assertEqual(canceled.data["status"], "canceled")
            self.assertNotIn("token_hash", canceled.data)

    def test_invalid_inputs_and_duplicate_are_bad_requests(self):
        for payload in (
            {}, {"email": "invalid", "role": "agent"},
            {**self.payload, "role": "superuser"},
            {**self.payload, "organization": self.organization.pk},
            {**self.payload, "token_hash": "forged"},
            {**self.payload, "email": self.admin.email},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(self.url, payload, format="json").status_code, 400)
        self.assertFalse(Invitation.objects.exists())
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 201)
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 400)
        self.assertEqual(Invitation.objects.count(), 1)

    def test_list_and_cancel_are_scoped_to_organization(self):
        invitation, _ = create_invitation(actor=self.admin, email="invitee@example.com", role="agent")
        other = Organization.objects.create(name="Beta", is_active=True)
        CustomUser.objects.filter(pk=self.admin.pk).update(organization=other)
        Subscription.objects.create(
            organization=other, starts_at=self.subscription.starts_at, ends_at=self.subscription.ends_at,
        )
        self.assertEqual(self.client.get(self.url).data["count"], 0)
        foreign = self.client.post(self.cancel_url(invitation.pk), {}, format="json")
        missing = self.client.post(self.cancel_url(invitation.pk + 1000), {}, format="json")
        self.assertEqual(foreign.status_code, 400)
        self.assertEqual(foreign.data, missing.data)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, Invitation.Status.PENDING)

    def assert_access_denied(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.payload, format="json").status_code, 403)
        self.assertEqual(self.client.post(self.cancel_url(1), {}, format="json").status_code, 403)

    def test_anonymous_and_non_admin_users_are_denied(self):
        self.client.logout()
        self.assert_access_denied()
        self.client.force_login(self.admin)
        for role in ("agent", "manager"):
            CustomUser.objects.filter(pk=self.admin.pk).update(role=role)
            self.assert_access_denied()

    def test_unverified_inactive_and_unsubscribed_users_are_denied(self):
        for changes in ({"email_verified_at": None, "is_active": False}, {"is_active": False}):
            CustomUser.objects.filter(pk=self.admin.pk).update(**changes)
            self.assert_access_denied()
            CustomUser.objects.filter(pk=self.admin.pk).update(is_active=True, email_verified_at=timezone.now())
        self.organization.is_active = False
        self.organization.save()
        self.assert_access_denied()
        self.organization.is_active = True
        self.organization.save()
        self.subscription.status = Subscription.Status.CANCELED
        self.subscription.save()
        self.assert_access_denied()

    def test_session_mutations_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        invitation, _ = create_invitation(actor=self.admin, email="existing@example.com", role="agent")
        self.assertEqual(client.post(self.url, self.payload, format="json").status_code, 403)
        self.assertEqual(client.post(self.cancel_url(invitation.pk), {}, format="json").status_code, 403)
        token = client.get(reverse("accounts:csrf")).data["csrf_token"]
        self.assertEqual(client.post(self.url, self.payload, format="json", HTTP_X_CSRFTOKEN=token).status_code, 201)
        self.assertEqual(client.post(self.cancel_url(invitation.pk), {}, format="json", HTTP_X_CSRFTOKEN=token).status_code, 200)


class InvitationTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.admin = CustomUser.objects.create_user(
            "admin@example.com", organization=self.organization, role=CustomUser.Role.ADMIN,
            is_active=True, email_verified_at=timezone.now(),
        )
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=30),
        )

    def invite(self, **changes):
        return create_invitation(**{
            "actor": self.admin, "email": " Agent@EXAMPLE.COM ", "role": CustomUser.Role.AGENT,
            **changes,
        })

    def test_creation_binds_organization_and_stores_only_token_hash(self):
        invitation, token = self.invite()
        self.assertEqual(invitation.organization_id, self.organization.pk)
        self.assertEqual(invitation.invited_by_id, self.admin.pk)
        self.assertEqual(invitation.email, "agent@example.com")
        self.assertEqual(invitation.token_hash, sha256(token.encode()).hexdigest())
        self.assertNotEqual(invitation.token_hash, token)
        self.assertTrue(invitation.is_pending)
        self.assertEqual(invitation_for_token(token), invitation)

    def test_invalid_expired_and_canceled_tokens_are_rejected(self):
        invitation, token = self.invite()
        for value in (None, "", "x" * 257, token + "x"):
            with self.assertRaises(ValidationError):
                invitation_for_token(value)
        with patch("apps.invitations.services.timezone.now", return_value=invitation.expires_at):
            with self.assertRaises(ValidationError):
                invitation_for_token(token)
        cancel_invitation(actor=self.admin, invitation_id=invitation.pk)
        with self.assertRaises(ValidationError):
            invitation_for_token(token)

    def test_duplicate_pending_rejected_but_expired_invitation_can_be_replaced(self):
        invitation, old_token = self.invite()
        with self.assertRaises(ValidationError):
            self.invite(email="AGENT@example.com")
        # Advance past expiry without relying on a cleanup task.
        with patch("apps.invitations.services.timezone.now", return_value=invitation.expires_at):
            replacement, token = self.invite()
        self.assertNotEqual(old_token, token)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, Invitation.Status.CANCELED)
        self.assertNotEqual(invitation.pk, replacement.pk)

    def test_existing_account_cannot_be_invited_to_another_organization(self):
        other = Organization.objects.create(name="Beta")
        CustomUser.objects.create_user("agent@example.com", organization=other, role="agent")
        with self.assertRaises(ValidationError):
            self.invite()
        self.assertFalse(Invitation.objects.exists())

    def test_non_admin_and_revoked_privileges_cannot_create_or_cancel(self):
        invitation, _ = self.invite()
        for changes in ({"role": "agent"}, {"role": "manager"}, {"is_active": False}):
            with self.subTest(changes=changes):
                CustomUser.objects.filter(pk=self.admin.pk).update(**changes)
                with self.assertRaises(PermissionDenied):
                    self.invite(email="new@example.com")
                with self.assertRaises(PermissionDenied):
                    cancel_invitation(actor=self.admin, invitation_id=invitation.pk)
                CustomUser.objects.filter(pk=self.admin.pk).update(role="admin", is_active=True)

    def test_inactive_organization_or_invalid_subscription_blocks_creation(self):
        self.organization.is_active = False
        self.organization.save()
        with self.assertRaises(PermissionDenied):
            self.invite()
        self.organization.is_active = True
        self.organization.save()
        self.subscription.status = Subscription.Status.CANCELED
        self.subscription.save()
        with self.assertRaises(PermissionDenied):
            self.invite()

    def test_cross_organization_cancel_is_rejected(self):
        invitation, _ = self.invite()
        other = Organization.objects.create(name="Beta", is_active=True)
        CustomUser.objects.filter(pk=self.admin.pk).update(organization=other)
        Subscription.objects.create(
            organization=other, starts_at=self.subscription.starts_at,
            ends_at=self.subscription.ends_at,
        )
        with self.assertRaises(ValidationError):
            cancel_invitation(actor=self.admin, invitation_id=invitation.pk)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, Invitation.Status.PENDING)

    def test_invalid_email_and_role_leave_no_invitation(self):
        for changes in ({"email": "invalid"}, {"role": "superuser"}):
            with self.assertRaises(ValidationError):
                self.invite(**changes)
        self.assertFalse(Invitation.objects.exists())

    def test_cancel_is_idempotent_and_allows_fresh_invitation(self):
        invitation, _ = self.invite()
        for _ in range(2):
            canceled = cancel_invitation(actor=self.admin, invitation_id=invitation.pk)
            self.assertFalse(canceled.is_pending)
        replacement, _ = self.invite()
        self.assertNotEqual(replacement.pk, invitation.pk)
