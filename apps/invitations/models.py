from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.accounts.models import CustomUser


class Invitation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CANCELED = "canceled", "Canceled"
        ACCEPTED = "accepted", "Accepted"

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="invitations",
    )
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    email = models.EmailField()
    role = models.CharField(max_length=20, choices=CustomUser.Role.choices)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    @property
    def is_pending(self):
        return self.status == self.Status.PENDING and self.expires_at > timezone.now()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("email"), "organization", condition=models.Q(status="pending"),
                name="invitations_unique_pending_email",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=CustomUser.Role.values), name="invitations_valid_role",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "canceled", "accepted"]), name="invitations_valid_status",
            ),
            models.CheckConstraint(
                condition=models.Q(expires_at__gt=models.F("created_at")),
                name="invitations_positive_lifetime",
            ),
        ]
