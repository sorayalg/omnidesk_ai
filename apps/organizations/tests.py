import uuid

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.db import IntegrityError, transaction

from .models import Organization, validate_timezone


class OrganizationTests(TestCase):
    def test_blank_organization_name_rejected(self):
        for name in ("", "   "):
            with self.subTest(name=name):
                with self.assertRaises(ValidationError):
                    Organization(name=name).full_clean()
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Organization.objects.create(name=name)

    def test_same_name_does_not_merge_organizations(self):
        first = Organization.objects.create(name="Alpha")
        second = Organization.objects.create(name="Alpha")
        self.assertNotEqual(first.pk, second.pk)
        self.assertNotEqual(first.public_id, second.public_id)

    def test_create_organization_with_defaults(self):
        organization = Organization.objects.create(name="Alpha")
        organization.refresh_from_db()

        self.assertEqual(organization.name, "Alpha")
        self.assertEqual(organization.timezone, "UTC")
        self.assertFalse(organization.is_active)
        self.assertIsInstance(organization.public_id, uuid.UUID)
        self.assertIsNotNone(organization.created_at)
        self.assertIsNotNone(organization.updated_at)

    def test_valid_timezone_can_be_validated_and_saved(self):
        organization = Organization(name="Alpha", timezone="Asia/Tehran")

        organization.full_clean()
        organization.save()
        organization.refresh_from_db()

        self.assertEqual(organization.timezone, "Asia/Tehran")

    def test_invalid_timezone_is_rejected(self):
        organization = Organization(name="Alpha", timezone="Invalid/Timezone")

        with self.assertRaises(ValidationError) as error:
            organization.full_clean()

        self.assertIn("timezone", error.exception.message_dict)

    def test_timezone_validator_rejects_unknown_zone(self):
        # Test the validator directly because field choices also reject this value.
        with self.assertRaisesMessage(ValidationError, "Enter a valid IANA time zone."):
            validate_timezone("Invalid/Timezone")
