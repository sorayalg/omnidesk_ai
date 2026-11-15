from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.organizations.models import Organization
from .models import Subscription


class SubscriptionTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Alpha", is_active=True)
        self.now = timezone.now()
        self.subscription = Subscription.objects.create(
            organization=self.organization, starts_at=self.now,
            ends_at=self.now + timedelta(days=30),
        )

    def test_start_is_inclusive_and_end_is_exclusive(self):
        self.assertFalse(Subscription.objects.valid(at=self.now - timedelta(microseconds=1)).exists())
        self.assertTrue(Subscription.objects.valid(at=self.now).exists())
        self.assertFalse(Subscription.objects.valid(at=self.subscription.ends_at).exists())

    def test_invalid_period_and_status_rejected_by_validation_and_database(self):
        for changes in ({"ends_at": self.now}, {"status": "unknown"}):
            with self.subTest(changes=changes):
                item = Subscription.objects.get(pk=self.subscription.pk)
                for field, value in changes.items():
                    setattr(item, field, value)
                with self.assertRaises(ValidationError):
                    item.full_clean()
                with self.assertRaises(IntegrityError), transaction.atomic():
                    item.save()

    def test_only_one_current_subscription_per_organization(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Subscription.objects.create(
                organization=self.organization, starts_at=self.now,
                ends_at=self.now + timedelta(days=1),
            )
