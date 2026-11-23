from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.contrib.auth.base_user import AbstractBaseUser
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .member_services import MemberChangeError, update_member
from .models import CustomUser


class MemberManagementSetup:
    def setUp(self):
        cache.clear()
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.admin = self.member("admin@example.com", role="admin")
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=30),
        )
        self.client = APIClient()
        self.client.force_login(self.admin)

    def member(self, email, **changes):
        return CustomUser.objects.create_user(email, **{
            "organization": self.organization, "role": "agent", "is_active": True,
            "email_verified_at": timezone.now(), **changes,
        })

    def url(self, user):
        return reverse("accounts:member-update", args=[user.pk])


class MemberManagementAPITests(MemberManagementSetup, TestCase):
    def test_role_change_is_scoped_and_response_excludes_session_version(self):
        member = self.member("agent@example.com")
        response = self.client.patch(self.url(member), {"role": "manager"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["role"], "manager")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotIn("session_version", response.data)
        self.assertNotIn("password", response.data)
        member.refresh_from_db()
        self.assertEqual(member.role, "manager")

    def test_last_verified_active_admin_cannot_be_demoted_or_disabled(self):
        self.member("inactive-admin@example.com", role="admin", is_active=False)
        self.member("unverified-admin@example.com", role="admin", is_active=False, email_verified_at=None)
        for payload in ({"role": "agent"}, {"is_active": False}, {"role": "manager", "is_active": False}):
            response = self.client.patch(self.url(self.admin), payload, format="json")
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.data["code"], "last_admin")
            self.admin.refresh_from_db()
            self.assertEqual(self.admin.role, "admin")
            self.assertTrue(self.admin.is_active)
            self.assertEqual(self.admin.session_version, 0)

    def test_management_handover_then_departing_admin_can_be_disabled(self):
        successor = self.member("successor@example.com", password="Unique-strong-827!")
        self.assertEqual(self.client.patch(self.url(successor), {"role": "admin"}, format="json").status_code, 200)
        successor_client = APIClient(enforce_csrf_checks=True)
        csrf = successor_client.get(reverse("accounts:csrf")).data["csrf_token"]
        login = successor_client.post(reverse("accounts:login"), {
            "email": successor.email, "password": "Unique-strong-827!",
        }, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(successor_client.get(reverse("accounts:members")).status_code, 200)
        self.assertEqual(self.client.patch(self.url(self.admin), {"role": "manager"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:me")).data["role"], "manager")
        self.assertEqual(self.client.get(reverse("accounts:members")).status_code, 403)
        response = successor_client.patch(self.url(self.admin), {"is_active": False}, format="json", HTTP_X_CSRFTOKEN=login.data["csrf_token"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 403)

    def test_self_deactivation_logs_out_when_another_admin_remains(self):
        self.member("other-admin@example.com", role="admin")
        response = self.client.patch(self.url(self.admin), {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "inactive")
        self.assertEqual(response.data["presence"], "offline")
        self.assertEqual(self.client.get(reverse("accounts:me")).status_code, 403)

    def test_all_old_sessions_stay_revoked_after_reactivation(self):
        member = self.member("agent@example.com", password="Unique-strong-827!")
        original_password = member.password
        devices = [APIClient(), APIClient()]
        for device in devices:
            device.force_login(member)
        self.assertEqual(self.client.patch(self.url(member), {"is_active": False}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(self.url(member), {"is_active": True}, format="json").status_code, 200)
        # Try only after reactivation: the old cookies must not come back to life.
        for device in devices:
            self.assertEqual(device.get(reverse("accounts:me")).status_code, 403)
            self.assertEqual(device.post(reverse("accounts:presence"), {}, format="json").status_code, 403)
        member.refresh_from_db()
        self.assertEqual(member.password, original_password)
        self.assertEqual(member.session_version, 1)
        fresh = APIClient(enforce_csrf_checks=True)
        csrf = fresh.get(reverse("accounts:csrf")).data["csrf_token"]
        self.assertEqual(fresh.post(reverse("accounts:login"), {
            "email": member.email, "password": "Unique-strong-827!",
        }, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 200)
        self.assertEqual(fresh.get(reverse("accounts:me")).status_code, 200)

    def test_foreign_missing_and_internal_targets_are_indistinguishable(self):
        other = Organization.objects.create(name="Beta", is_active=True)
        foreign = self.member("foreign@example.com", organization=other)
        internal = CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")
        responses = [self.client.patch(reverse("accounts:member-update", args=[pk]), {"role": "agent"}, format="json")
                     for pk in (foreign.pk, internal.pk, internal.pk + 1000)]
        for response in responses:
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.data, responses[0].data)
        foreign.refresh_from_db()
        self.assertTrue(foreign.is_active)

    def test_only_eligible_organization_admins_can_mutate(self):
        member = self.member("member@example.com")
        for user in (None, member, self.member("manager@example.com", role="manager"),
                     CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")):
            client = APIClient()
            if user:
                client.force_login(user)
            self.assertEqual(client.patch(self.url(member), {"role": "admin"}, format="json").status_code, 403)
        self.subscription.status = "canceled"
        self.subscription.save()
        self.assertEqual(self.client.patch(self.url(member), {"role": "admin"}, format="json").status_code, 403)

    def test_csrf_and_untrusted_origins_are_rejected(self):
        member = self.member("member@example.com")
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.patch(self.url(member), {"role": "admin"}, format="json").status_code, 403)
        csrf = client.get(reverse("accounts:csrf")).data["csrf_token"]
        self.assertEqual(client.patch(self.url(member), {"role": "admin"}, format="json", HTTP_X_CSRFTOKEN=csrf, HTTP_ORIGIN="https://foreign.example").status_code, 403)
        member.refresh_from_db()
        self.assertEqual(member.role, "agent")
        self.assertEqual(client.patch(self.url(member), {"role": "admin"}, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 200)

    def test_unknown_fields_invalid_roles_and_empty_changes_are_rejected(self):
        member = self.member("member@example.com")
        for payload in ({}, {"role": "superuser"}, {"organization": self.organization.pk},
                        {"is_staff": True}, {"session_version": 0}, {"email_verified_at": timezone.now().isoformat()},
                        {"password": "changed"}, {"email": "different@example.com"}):
            self.assertEqual(self.client.patch(self.url(member), payload, format="json").status_code, 400)
        member.refresh_from_db()
        self.assertEqual(member.role, "agent")
        self.assertEqual(member.email, "member@example.com")

    def test_unverified_activation_and_inactive_admin_promotion_are_rejected(self):
        unverified = self.member("unverified@example.com", is_active=False, email_verified_at=None)
        response = self.client.patch(self.url(unverified), {"is_active": True}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "unverified_account")
        inactive = self.member("inactive@example.com", is_active=False)
        response = self.client.patch(self.url(inactive), {"role": "admin"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "ineligible_admin")
        self.assertEqual(self.client.patch(self.url(inactive), {"role": "admin", "is_active": True}, format="json").status_code, 200)

    def test_stale_actor_cannot_retain_revoked_privileges(self):
        member = self.member("member@example.com")
        CustomUser.objects.filter(pk=self.admin.pk).update(role="agent")
        with self.assertRaises(PermissionDenied):
            update_member(actor=self.admin, member_id=member.pk, role="admin")
        member.refresh_from_db()
        self.assertEqual(member.role, "agent")

    def test_session_hash_preserves_existing_sessions_and_secret_fallbacks(self):
        self.assertEqual(self.admin.get_session_auth_hash(), AbstractBaseUser._get_session_auth_hash(self.admin))
        self.admin.session_version = 1
        old_hash = self.admin.get_session_auth_hash()
        from django.conf import settings
        old_secret = settings.SECRET_KEY
        with self.settings(SECRET_KEY="rotated-secret", SECRET_KEY_FALLBACKS=[old_secret]):
            self.assertIn(old_hash, list(self.admin.get_session_auth_fallback_hash()))
            self.assertNotEqual(self.admin.get_session_auth_hash(), old_hash)


class ConcurrentAdminChangeTests(MemberManagementSetup, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_simultaneous_self_demotions_leave_one_active_admin(self):
        second = self.member("second@example.com", role="admin")
        barrier = Barrier(2)

        def demote(pk):
            close_old_connections()
            try:
                actor = CustomUser.objects.get(pk=pk)
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout TO '5s'")
                barrier.wait(timeout=5)
                try:
                    update_member(actor=actor, member_id=pk, role="agent")
                    return "updated"
                except MemberChangeError as error:
                    return error.code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(demote, [self.admin.pk, second.pk]))
        self.assertCountEqual(results, ["updated", "last_admin"])
        self.assertEqual(CustomUser.objects.filter(organization=self.organization, role="admin", is_active=True).count(), 1)


class RemoveMemberTests(MemberManagementSetup, TestCase):
    def test_remove_preserves_identity_and_allows_reinvitation(self):
        from apps.invitations.services import create_invitation
        from apps.calendar.models import CalendarEvent, GoogleCalendarConnection
        member = self.member("test@example.com")
        event = CalendarEvent.objects.create(owner=member, organization=self.organization, title="Private", kind="task", starts_at=timezone.now(), ends_at=timezone.now() + timedelta(hours=1))
        GoogleCalendarConnection.objects.create(owner=member, organization=self.organization, encrypted_credentials="encrypted")
        response = self.client.delete(self.url(member))
        self.assertEqual(response.status_code, 204)
        member.refresh_from_db()
        self.assertFalse(member.is_active)
        self.assertIsNotNone(member.removed_at)
        self.assertFalse(member.has_usable_password())
        self.assertTrue(CalendarEvent.objects.filter(pk=event.pk, owner=member).exists())
        self.assertFalse(GoogleCalendarConnection.objects.filter(owner=member).exists())
        self.assertNotIn(member.pk, [row["id"] for row in self.client.get(reverse("accounts:members")).data["results"]])
        invitation, _ = create_invitation(actor=self.admin, email="test@example.com", role="agent")
        self.assertEqual(invitation.email, "test@example.com")
        self.assertEqual(self.client.patch(self.url(member), {"is_active": True}, format="json").status_code, 404)

    def test_cannot_remove_self_or_other_organization_member(self):
        self.assertEqual(self.client.delete(self.url(self.admin)).status_code, 409)
        other = Organization.objects.create(name="Other")
        member = self.member("other@example.com", organization=other)
        self.assertEqual(self.client.delete(self.url(member)).status_code, 404)
