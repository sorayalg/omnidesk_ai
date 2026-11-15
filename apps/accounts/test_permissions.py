from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import CustomUser


class WorkspaceView(APIView):
    def get(self, request):
        return Response({"detail": "Workspace accessible."})


class AccountView(WorkspaceView):
    permission_classes = [IsAuthenticated]


class OrganizationAccessTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Alpha", is_active=False)
        self.user = CustomUser.objects.create_user(
            "owner@example.com", organization=self.organization,
            role=CustomUser.Role.ADMIN, is_active=True, email_verified_at=timezone.now(),
        )
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=timezone.now() - timedelta(days=1),
            ends_at=timezone.now() + timedelta(days=1),
        )

    def response(self, view, user=None):
        request = APIRequestFactory().get("/")
        if user is not None:
            force_authenticate(request, user=user)
        return view.as_view()(request)

    def test_inactive_organization_can_access_account_but_not_workspace(self):
        self.assertEqual(self.response(AccountView, self.user).status_code, 200)
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)

    def test_active_organization_can_access_workspace(self):
        self.organization.is_active = True
        self.organization.save(update_fields=["is_active"])
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 200)

    def test_disabling_organization_revokes_workspace_access(self):
        self.organization.is_active = True
        self.organization.save(update_fields=["is_active"])
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 200)
        self.organization.is_active = False
        self.organization.save(update_fields=["is_active"])
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)

    def test_anonymous_and_internal_users_cannot_access_workspace(self):
        self.assertEqual(self.response(WorkspaceView).status_code, 403)
        internal = CustomUser.objects.create_superuser("internal@example.com", "Strong-pass-927!")
        self.assertEqual(self.response(WorkspaceView, internal).status_code, 403)

    def test_inactive_or_unverified_user_cannot_access_workspace(self):
        self.organization.is_active = True
        self.organization.save(update_fields=["is_active"])
        self.user.is_active = False
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)
        self.user.is_active = True
        self.user.email_verified_at = None
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)

    def test_missing_expired_future_and_canceled_subscription_deny_workspace(self):
        self.organization.is_active = True
        self.organization.save(update_fields=["is_active"])
        now = timezone.now()
        for changes in (
            {"ends_at": now},
            {"starts_at": now + timedelta(hours=1), "ends_at": now + timedelta(days=2)},
            {"starts_at": now - timedelta(days=1), "status": Subscription.Status.CANCELED},
        ):
            Subscription.objects.filter(pk=self.subscription.pk).update(**changes)
            self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)
            self.assertEqual(self.response(AccountView, self.user).status_code, 200)
        self.subscription.delete()
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)

    def test_another_organizations_subscription_does_not_grant_access(self):
        self.organization.is_active = True
        self.organization.save(update_fields=["is_active"])
        other = Organization.objects.create(name="Beta", is_active=True)
        self.subscription.organization = other
        self.subscription.save(update_fields=["organization"])
        self.assertEqual(self.response(WorkspaceView, self.user).status_code, 403)
