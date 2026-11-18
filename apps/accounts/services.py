"""Organization onboarding; public callers never supply roles or privileges."""
from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from urllib.parse import urlencode

from apps.organizations.models import Organization
from .models import CustomUser

TOKEN_SALT = "accounts.organization-signup.email.v1"


def verification_token(user):
    return signing.dumps({"user_id": user.pk, "email": user.email}, salt=TOKEN_SALT)


def verification_user(token, *, lock=False):
    try:
        payload = signing.loads(token, salt=TOKEN_SALT, max_age=settings.EMAIL_VERIFICATION_TIMEOUT)
        query = CustomUser.objects.select_for_update() if lock else CustomUser.objects
        return query.get(
            pk=payload["user_id"], email=payload["email"],
            account_type=CustomUser.AccountType.ORGANIZATION, role=CustomUser.Role.ADMIN,
            is_staff=False, is_superuser=False, is_active=False,
            email_verified_at__isnull=True, organization__isnull=False,
        )
    except (signing.BadSignature, CustomUser.DoesNotExist, KeyError, TypeError, ValueError):
        raise ValidationError(_("Verification link is invalid, expired, or already used.")) from None


def send_verification_email(user):
    path = reverse("accounts:verify-email")
    url = settings.PUBLIC_BASE_URL.rstrip("/") + path + "?" + urlencode({"token": verification_token(user)})
    send_mail(
        _("Verify your OmniDesk AI email"),
        _("Preview your email verification link:\n\n%(url)s\n\nIf you did not sign up, ignore this message.") % {"url": url},
        settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False,
    )


@transaction.atomic
def register_organization(*, organization_name, first_name, last_name, email, password):
    organization = Organization(name=organization_name, is_active=True)
    organization.full_clean()
    organization.save()
    user = CustomUser.objects.create_user(
        email, password, first_name=first_name, last_name=last_name,
        organization=organization, role=CustomUser.Role.ADMIN,
        account_type=CustomUser.AccountType.ORGANIZATION,
        is_active=False, is_staff=False, is_superuser=False,
    )
    # A synchronous delivery failure rolls back both records, allowing a retry.
    send_verification_email(user)
    return user


@transaction.atomic
def confirm_email(token):
    user = verification_user(token, lock=True)
    user.email_verified_at = timezone.now()
    user.is_active = True
    user.full_clean()
    user.save(update_fields=["email_verified_at", "is_active"])
    return user
