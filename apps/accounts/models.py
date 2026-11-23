
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac

from .managers import CustomUserManager


class CustomUser(AbstractUser):
    class AccountType(models.TextChoices):
        INTERNAL = "internal", "OmniDesk staff"
        ORGANIZATION = "organization", "Organization user"

    class Role(models.TextChoices):
        ADMIN = "admin", "Organization administrator"
        MANAGER = "manager", "Support manager"
        AGENT = "agent", "Support agent"
        ENGINEER = "engineer", "Engineer"

    username = None
    email = models.EmailField("email address", unique=True)
    account_type = models.CharField(
        max_length=20, choices=AccountType.choices, default=AccountType.ORGANIZATION,
    )
    is_active = models.BooleanField(default=False)
    removed_at = models.DateTimeField(null=True, blank=True, editable=False)
    email_verified_at = models.DateTimeField(null=True, blank=True, editable=False)
    session_version = models.PositiveBigIntegerField(default=0, editable=False)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.PROTECT,
        related_name="users",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=20, choices=Role.choices, blank=True, default="")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(condition=models.Q(removed_at__isnull=True) | models.Q(is_active=False), name="accounts_removed_user_inactive"),
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.UniqueConstraint(
                fields=["is_superuser"], condition=models.Q(is_superuser=True),
                name="accounts_single_superuser",
            ),
            models.CheckConstraint(
                condition=(models.Q(account_type="internal") | models.Q(is_active=False)
                           | models.Q(email_verified_at__isnull=False)),
                name="accounts_active_customer_verified_email",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(account_type="internal", organization__isnull=True, role="", is_staff=True)
                    | models.Q(
                        account_type="organization",
                        organization__isnull=False,
                        role__in=["admin", "manager", "agent", "engineer"],
                        is_staff=False,
                        is_superuser=False,
                    )
                ),
                name="accounts_user_valid_organization_access",
            ),
        ]

    def clean(self):
        super().clean()
        self.email = self.__class__.objects.normalize_email(self.email)
        if self.account_type == self.AccountType.ORGANIZATION and self.is_active and self.email_verified_at is None:
            raise ValidationError({"is_active": "Verify the customer's email before activation."})
        if self.account_type == self.AccountType.INTERNAL:
            if self.organization_id is not None:
                raise ValidationError({"organization": "Internal accounts cannot belong to customer organizations."})
            if not self.is_staff:
                raise ValidationError({"is_staff": "Internal accounts must be staff accounts."})
            if self.role:
                raise ValidationError({"role": "Internal users cannot have an organization role."})
        elif self.account_type == self.AccountType.ORGANIZATION:
            errors = {}
            if self.organization_id is None:
                errors["organization"] = "Organization users must belong to an organization."
            if self.role not in self.Role.values:
                errors["role"] = "Organization users must have a valid role."
            if self.is_staff:
                errors["is_staff"] = "Organization users cannot access Django admin."
            if self.is_superuser:
                errors["is_superuser"] = "Organization users cannot be superusers."
            if errors:
                raise ValidationError(errors)
        else:
            raise ValidationError({"account_type": "Select a valid account type."})

    def __str__(self):
        return self.email

    def _get_session_auth_hash(self, secret=None):
        original = super()._get_session_auth_hash(secret=secret)
        # Preserve existing sessions on migration, while making revocation durable
        # across deactivation/reactivation and SECRET_KEY fallback rotation.
        if self.session_version == 0:
            return original
        return salted_hmac(
            "accounts.CustomUser.session_version", f"{original}:{self.session_version}",
            secret=secret, algorithm="sha256",
        ).hexdigest()

