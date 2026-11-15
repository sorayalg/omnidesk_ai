from django.db import models
from django.utils import timezone


class SubscriptionQuerySet(models.QuerySet):
    def valid(self, *, at=None):
        at = timezone.now() if at is None else at
        return self.filter(status="active", starts_at__lte=at, ends_at__gt=at)


class Subscription(models.Model):
    """Current entitlement per organization; payment history is a separate concern."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CANCELED = "canceled", "Canceled"

    organization = models.OneToOneField(
        "organizations.Organization", on_delete=models.PROTECT, related_name="subscription",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SubscriptionQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="subscriptions_positive_period",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "canceled"]),
                name="subscriptions_valid_status",
            ),
        ]
