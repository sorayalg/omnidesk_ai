from datetime import timedelta

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.organizations.models import Organization
from .models import Subscription


class SubscriptionAdminTests(TestCase):
    def setUp(self):
        self.owner = CustomUser.objects.create_superuser("owner@example.com", "Strong-pass-927!")
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=30),
        )
        self.change_url = reverse("admin:subscriptions_subscription_change", args=[self.subscription.pk])
        self.add_url = reverse("admin:subscriptions_subscription_add")

    def data(self, *, status="active", ends_at=None, organization=None):
        end = ends_at or self.subscription.ends_at
        return {
            "organization": organization or self.organization.pk, "status": status,
            "starts_at_0": self.subscription.starts_at.strftime("%Y-%m-%d"),
            "starts_at_1": self.subscription.starts_at.strftime("%H:%M:%S"),
            "ends_at_0": end.strftime("%Y-%m-%d"), "ends_at_1": end.strftime("%H:%M:%S"),
            "_save": "Save",
        }

    def test_superuser_can_create_renew_and_cancel_with_admin_history(self):
        self.client.force_login(self.owner)
        other = Organization.objects.create(name="Beta", is_active=True)
        self.assertEqual(self.client.post(self.add_url, self.data(organization=other.pk)).status_code, 302)
        self.assertTrue(Subscription.objects.filter(organization=other).exists())
        renewed_end = self.subscription.ends_at + timedelta(days=30)
        self.assertEqual(self.client.post(self.change_url, self.data(ends_at=renewed_end)).status_code, 302)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.ends_at.date(), renewed_end.date())
        self.assertEqual(self.client.post(self.change_url, self.data(status="canceled")).status_code, 302)
        self.assertFalse(Subscription.objects.valid().filter(pk=self.subscription.pk).exists())
        self.assertTrue(LogEntry.objects.filter(
            user=self.owner, object_id=str(self.subscription.pk),
            content_type__app_label="subscriptions", action_flag=CHANGE,
        ).exists())

    def test_staff_with_all_permissions_cannot_read_or_modify_subscriptions(self):
        staff = CustomUser.objects.create_user(
            "staff@example.com", account_type=CustomUser.AccountType.INTERNAL, is_staff=True,
        )
        staff.user_permissions.set(Permission.objects.all())
        self.client.force_login(staff)
        for url in (
            reverse("admin:subscriptions_subscription_changelist"), self.add_url, self.change_url,
            reverse("admin:subscriptions_subscription_delete", args=[self.subscription.pk]),
        ):
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    self.assertEqual(method(url, self.data()).status_code, 403)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "active")

    def test_organization_admin_cannot_enter_subscription_admin(self):
        user = CustomUser.objects.create_user(
            "customer@example.com", organization=self.organization, role=CustomUser.Role.ADMIN,
            is_active=True, email_verified_at=timezone.now(),
        )
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.change_url).status_code, 302)
        self.assertEqual(self.client.post(self.change_url, self.data(status="canceled")).status_code, 302)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, "active")

    def test_superuser_cannot_reassign_or_delete_subscription(self):
        self.client.force_login(self.owner)
        other = Organization.objects.create(name="Beta", is_active=True)
        self.assertEqual(self.client.post(self.change_url, self.data(organization=other.pk)).status_code, 302)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.organization_id, self.organization.pk)
        url = reverse("admin:subscriptions_subscription_delete", args=[self.subscription.pk])
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
        self.assertTrue(Subscription.objects.filter(pk=self.subscription.pk).exists())

    def test_invalid_dates_do_not_change_subscription(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.change_url, self.data(
            ends_at=self.subscription.starts_at - timedelta(days=1),
        ))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["adminform"].form.errors)
        self.subscription.refresh_from_db()
        self.assertGreater(self.subscription.ends_at, self.subscription.starts_at)
