from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import Invitation
from .services import cancel_invitation, create_invitation, invitation_for_token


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
