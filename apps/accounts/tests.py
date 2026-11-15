from django.contrib.auth import authenticate
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import CustomUserCreationForm
from .models import CustomUser
from apps.organizations.models import Organization


class CustomUserTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Alpha", is_active=True)

    def create_customer(self, email, password=None):
        return CustomUser.objects.create_user(
            email, password, organization=self.organization, role=CustomUser.Role.AGENT,
        )

    def test_create_user_without_username(self):
        user = self.create_customer("agent@EXAMPLE.COM", "Strong-pass-927!")
        user.refresh_from_db()
        self.assertEqual(user.email, "agent@example.com")
        self.assertTrue(user.check_password("Strong-pass-927!"))
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertIsNone(user.email_verified_at)
        self.assertNotIn("username", {f.name for f in user._meta.fields})

    def test_email_required(self):
        for email in (None, "", "   "):
            with self.subTest(email=email), self.assertRaises(ValueError):
                CustomUser.objects.create_user(email)

    def test_duplicate_email_rejected_by_database(self):
        self.create_customer("agent@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create(
                email="agent@example.com", organization=self.organization, role=CustomUser.Role.AGENT,
            )

    def test_authentication_with_email(self):
        user = self.create_customer("agent@example.com", "Strong-pass-927!")
        self.assertIsNone(authenticate(email=user.email, password="Strong-pass-927!"))
        user.email_verified_at = timezone.now()
        user.is_active = True
        user.save()
        self.assertEqual(authenticate(email="AGENT@EXAMPLE.COM", password="Strong-pass-927!"), user)
        self.assertIsNone(authenticate(email=user.email, password="wrong"))
        user.is_active = False
        user.save()
        self.assertIsNone(authenticate(email=user.email, password="Strong-pass-927!"))

    def test_email_case_variants_rejected_by_database(self):
        self.create_customer("agent@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create(
                email="AGENT@example.com", organization=self.organization, role=CustomUser.Role.AGENT,
            )

    def test_only_one_superuser_allowed(self):
        CustomUser.objects.create_superuser("owner@example.com", "Strong-pass-927!")
        with self.assertRaises(ValidationError):
            CustomUser.objects.create_superuser("second@example.com", "Strong-pass-927!")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create(email="direct@example.com", is_staff=True, is_superuser=True,
                                      account_type=CustomUser.AccountType.INTERNAL)

    def test_unverified_customer_cannot_be_activated(self):
        user = self.create_customer("agent@example.com")
        user.is_active = True
        with self.assertRaises(ValidationError):
            user.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            user.save()

    def test_inactive_organization_allows_account_login_and_existing_session(self):
        user = self.create_customer("agent@example.com", "Strong-pass-927!")
        user.email_verified_at = timezone.now()
        user.is_active = True
        user.save()
        self.assertTrue(self.client.login(email=user.email, password="Strong-pass-927!"))
        from django.contrib.auth import get_user
        from django.http import HttpRequest

        request = HttpRequest()
        request.session = self.client.session
        self.assertEqual(get_user(request), user)
        self.organization.is_active = False
        self.organization.save()
        self.assertEqual(authenticate(email=user.email, password="Strong-pass-927!"), user)
        self.assertEqual(get_user(request), user)

    def test_create_superuser(self):
        user = CustomUser.objects.create_superuser("admin@example.com", "Strong-pass-927!")
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_active)

    def test_superuser_flags_required(self):
        for flags in ({"is_staff": False}, {"is_superuser": False}):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                CustomUser.objects.create_superuser("admin@example.com", **flags)

    def test_creation_form_uses_email_and_hashes_password(self):
        form = CustomUserCreationForm(data={
            "email": "agent@example.com", "first_name": "Alex", "last_name": "Smith",
            "account_type": CustomUser.AccountType.ORGANIZATION,
            "organization": self.organization.pk, "role": CustomUser.Role.AGENT,
            "password1": "Strong-pass-927!", "password2": "Strong-pass-927!",
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertTrue(user.check_password("Strong-pass-927!"))

    def test_admin_login_and_user_forms(self):
        user = CustomUser.objects.create_superuser("admin@example.com", "Strong-pass-927!")
        response = self.client.post(reverse("admin:login"), {
            "username": user.email, "password": "Strong-pass-927!", "next": reverse("admin:index"),
        })
        self.assertEqual(response.status_code, 302)
        for url in (reverse("admin:accounts_customuser_add"),
                    reverse("admin:accounts_customuser_change", args=[user.pk])):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class InternalUserAdminTests(TestCase):
    def setUp(self):
        self.owner = CustomUser.objects.create_superuser("owner@example.com", "Strong-pass-927!")
        self.staff = CustomUser.objects.create_user("staff@example.com", is_staff=True,
                                                   account_type=CustomUser.AccountType.INTERNAL)
        # Even explicitly assigned permissions must not bypass this policy.
        self.staff.user_permissions.set(Permission.objects.all())

    def test_staff_cannot_manage_users_even_with_permissions(self):
        self.client.force_login(self.staff)
        urls = [
            reverse("admin:accounts_customuser_changelist"),
            reverse("admin:accounts_customuser_add"),
            reverse("admin:accounts_customuser_change", args=[self.owner.pk]),
            reverse("admin:accounts_customuser_change", args=[self.staff.pk]),
            reverse("admin:accounts_customuser_delete", args=[self.owner.pk]),
            reverse("admin:auth_user_password_change", args=[self.owner.pk]),
        ]
        for url in urls:
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    self.assertEqual(method(url).status_code, 403)
        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_superuser)

    def test_staff_forged_creation_request_does_not_create_internal_user(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("admin:accounts_customuser_add"), {
            "email": "forged@example.com", "is_staff": "on", "is_superuser": "on",
            "password1": "Strong-pass-927!", "password2": "Strong-pass-927!",
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(CustomUser.objects.filter(email="forged@example.com").exists())

    def test_superuser_can_create_internal_staff_in_admin(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("admin:accounts_customuser_add"), {
            "email": "newstaff@example.com", "is_staff": "on",
            "account_type": CustomUser.AccountType.INTERNAL, "is_active": "on",
            "password1": "Strong-pass-927!", "password2": "Strong-pass-927!",
            "usable_password": "true",
        })
        self.assertEqual(response.status_code, 302)
        user = CustomUser.objects.get(email="newstaff@example.com")
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertIsNone(user.organization_id)
        self.assertTrue(user.check_password("Strong-pass-927!"))


class OrganizationUserTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Alpha", is_active=True)

    def test_customer_manager_requires_organization(self):
        with self.assertRaises(ValidationError):
            CustomUser.objects.create_user("buyer@example.com", "Strong-pass-927!")

    def test_customer_creation_form_requires_organization(self):
        form = CustomUserCreationForm(data={
            "email": "buyer@example.com",
            "account_type": CustomUser.AccountType.ORGANIZATION,
            "password1": "Strong-pass-927!", "password2": "Strong-pass-927!",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("organization", form.errors)

    def test_internal_staff_has_no_customer_organization(self):
        user = CustomUser.objects.create_user(
            "staff@example.com", is_staff=True, account_type=CustomUser.AccountType.INTERNAL,
        )
        self.assertIsNone(user.organization_id)
        self.assertEqual(user.role, "")

    def test_internal_accounts_reject_customer_roles(self):
        with self.assertRaises(ValidationError):
            CustomUser.objects.create_user(
                "staff@example.com", account_type=CustomUser.AccountType.INTERNAL,
                is_staff=True, role=CustomUser.Role.AGENT,
            )

    def test_customer_organization_cannot_authenticate_as_internal_staff(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create(
                email="forged@example.com", organization=self.organization,
                is_staff=True,
            )

    def test_internal_accounts_cannot_join_customer_organizations(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create(
                email="staff@example.com", account_type=CustomUser.AccountType.INTERNAL,
                is_staff=True, organization=self.organization,
            )

    def test_customer_cannot_drop_organization_and_role(self):
        user = CustomUser.objects.create_user(
            "agent@example.com", organization=self.organization, role=CustomUser.Role.AGENT,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.filter(pk=user.pk).update(organization=None, role="")

    def test_organization_roles_cannot_enter_admin(self):
        for role in CustomUser.Role.values:
            with self.subTest(role=role):
                user = CustomUser.objects.create_user(
                    f"{role}@example.com", "Strong-pass-927!",
                    organization=self.organization, role=role,
                    is_active=True, email_verified_at=timezone.now(),
                )
                self.assertFalse(user.is_staff)
                self.assertFalse(user.is_superuser)
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
                self.client.logout()

    def test_invalid_access_combinations_rejected_by_validation_and_database(self):
        combinations = [
            {},
            {"is_superuser": True},
            {"organization": self.organization},
            {"organization": self.organization, "role": "invalid"},
            {"organization": self.organization, "role": "admin", "is_staff": True},
            {"organization": self.organization, "role": "admin", "is_superuser": True},
            {"role": "agent"},
        ]
        for fields in combinations:
            with self.subTest(fields=fields):
                user = CustomUser(email="invalid@example.com", **fields)
                with self.assertRaises(ValidationError):
                    user.full_clean()
                with self.assertRaises(IntegrityError), transaction.atomic():
                    user.save()

    def test_customer_cannot_be_promoted_by_direct_update(self):
        user = CustomUser.objects.create_user(
            "agent@example.com", organization=self.organization, role=CustomUser.Role.AGENT,
        )
        for flag in ("is_staff", "is_superuser"):
            with self.subTest(flag=flag), self.assertRaises(IntegrityError), transaction.atomic():
                CustomUser.objects.filter(pk=user.pk).update(**{flag: True})

    def test_superuser_cannot_belong_to_customer_organization(self):
        with self.assertRaises(ValidationError):
            CustomUser.objects.create_superuser(
                "admin@example.com", "Strong-pass-927!",
                organization=self.organization, role=CustomUser.Role.ADMIN,
            )

    def test_organization_with_users_cannot_be_deleted(self):
        from django.db.models.deletion import ProtectedError

        CustomUser.objects.create_user(
            "agent@example.com", organization=self.organization, role=CustomUser.Role.AGENT,
        )
        with self.assertRaises(ProtectedError):
            self.organization.delete()

    def test_admin_creation_form_accepts_organization_and_role(self):
        form = CustomUserCreationForm(data={
            "email": "agent@example.com", "organization": self.organization.pk,
            "account_type": CustomUser.AccountType.ORGANIZATION,
            "role": CustomUser.Role.AGENT,
            "password1": "Strong-pass-927!", "password2": "Strong-pass-927!",
        })
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.organization, self.organization)
        self.assertEqual(user.role, CustomUser.Role.AGENT)
