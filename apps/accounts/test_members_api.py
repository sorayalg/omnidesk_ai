from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.invitations.services import accept_invitation, create_invitation
from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import CustomUser


class OrganizationMembersAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.admin = self.member("admin@example.com", role="admin", first_name="Alex", last_name="Morgan")
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=30),
        )
        self.client = APIClient()
        self.client.force_login(self.admin)
        self.url = reverse("accounts:members")

    def member(self, email, **changes):
        return CustomUser.objects.create_user(email, **{
            "organization": self.organization, "role": "agent", "is_active": True,
            "email_verified_at": timezone.now(), **changes,
        })

    def test_list_includes_admin_statuses_and_only_public_fields(self):
        active = self.member("agent@example.com", first_name="Sam", last_name="Agent")
        inactive = self.member("inactive@example.com", is_active=False)
        unverified = self.member("unverified@example.com", is_active=False, email_verified_at=None)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response.data["count"], 4)
        results = {row["id"]: row for row in response.data["results"]}
        self.assertEqual(results[self.admin.pk]["role"], "admin")
        self.assertEqual(results[active.pk]["first_name"], "Sam")
        self.assertEqual(results[active.pk]["last_name"], "Agent")
        self.assertEqual(results[active.pk]["status"], "active")
        self.assertIsNone(results[active.pk]["last_login"])
        self.assertEqual(results[inactive.pk]["status"], "inactive")
        self.assertEqual(results[unverified.pk]["status"], "unverified")
        for row in results.values():
            self.assertEqual(set(row), {"id", "first_name", "last_name", "email", "role", "status", "last_login", "presence", "devices"})

    def test_organization_query_cannot_expose_another_organizations_members_or_staff(self):
        other = Organization.objects.create(name="Beta", is_active=True)
        self.member("foreign@example.com", organization=other)
        CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")
        response = self.client.get(self.url, {"organization": other.pk, "organization_id": other.pk})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["email"], self.admin.email)

    def test_anonymous_agent_manager_and_internal_users_are_denied(self):
        users = [None, self.member("agent@example.com"), self.member("manager@example.com", role="manager"),
                 CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")]
        for user in users:
            client = APIClient()
            if user:
                client.force_login(user)
            self.assertEqual(client.get(self.url).status_code, 403)

    def test_revoked_account_and_subscription_access_are_checked_on_every_request(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        for changes in ({"role": "agent"}, {"is_active": False}, {"is_active": False, "email_verified_at": None}):
            CustomUser.objects.filter(pk=self.admin.pk).update(**changes)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            CustomUser.objects.filter(pk=self.admin.pk).update(role="admin", is_active=True, email_verified_at=timezone.now())
            self.client.force_login(self.admin)
        self.organization.is_active = False
        self.organization.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.organization.is_active = True
        self.organization.save(update_fields=["is_active"])
        for changes in ({"status": "canceled"}, {"ends_at": timezone.now()}, {"starts_at": timezone.now() + timedelta(days=1)}):
            Subscription.objects.filter(pk=self.subscription.pk).update(**changes)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            Subscription.objects.filter(pk=self.subscription.pk).update(
                status="active", starts_at=timezone.now() - timedelta(days=1), ends_at=timezone.now() + timedelta(days=30),
            )

    def test_pagination_is_bounded_and_stable(self):
        for index in range(52):
            self.member(f"agent{index}@example.com")
        first = self.client.get(self.url, {"page_size": 1000})
        second = self.client.get(self.url, {"page": 2})
        self.assertEqual(first.data["count"], 53)
        self.assertEqual(len(first.data["results"]), 50)
        self.assertEqual(len(second.data["results"]), 3)
        first_ids = {row["id"] for row in first.data["results"]}
        second_ids = {row["id"] for row in second.data["results"]}
        self.assertFalse(first_ids & second_ids)
        self.assertIsNotNone(first.data["next"])
        self.assertIsNone(second.data["next"])
        self.assertEqual(self.client.get(self.url, {"page": 0}).status_code, 404)

    def test_read_only_endpoint_rejects_mutation(self):
        for method in ("post", "put", "patch", "delete"):
            self.assertEqual(getattr(self.client, method)(self.url, {}, format="json").status_code, 405)
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_accepted_invitation_joins_members_and_login_updates_last_login(self):
        invitation, token = create_invitation(actor=self.admin, email="new@example.com", role="agent")
        self.assertEqual(self.client.get(self.url).data["count"], 1)
        accept_invitation(token=token, first_name="New", last_name="Member", password="Unique-strong-827!")
        members = self.client.get(self.url).data["results"]
        new = next(row for row in members if row["email"] == invitation.email)
        self.assertEqual(new["status"], "active")
        self.assertIsNone(new["last_login"])
        member_client = APIClient(enforce_csrf_checks=True)
        csrf = member_client.get(reverse("accounts:csrf")).data["csrf_token"]
        response = member_client.post(reverse("accounts:login"), {
            "email": invitation.email, "password": "Unique-strong-827!",
        }, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200)
        new = next(row for row in self.client.get(self.url).data["results"] if row["email"] == invitation.email)
        self.assertIsNotNone(new["last_login"])
