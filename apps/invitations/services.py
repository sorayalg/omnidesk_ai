import secrets
from datetime import timedelta
from hashlib import sha256
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import Invitation


class InvitationDeliveryError(Exception):
    pass


def send_invitation_email(invitation, token):
    url = settings.PUBLIC_BASE_URL.rstrip("/") + reverse("invitations:accept")
    url += "?" + urlencode({"token": token})
    try:
        delivered = send_mail(
            "Your OmniDesk AI invitation",
            f"You have been invited to join {invitation.organization.name}.\n\n"
            f"Review your invitation: {url}\n\n"
            f"Expires at: {invitation.expires_at.isoformat()}\n\n"
            "If you did not expect this invitation, you can ignore this email.",
            settings.DEFAULT_FROM_EMAIL, [invitation.email], fail_silently=False,
        )
        if delivered != 1:
            raise InvitationDeliveryError("Invitation email was not sent.")
    except Exception:
        # Do not expose SMTP errors that could contain recipient or token data.
        raise InvitationDeliveryError("Invitation email delivery unavailable.") from None


def _authorized_organization(actor):
    # Reload privileges so stale caller objects cannot retain revoked access.
    user = CustomUser.objects.get(pk=actor.pk)
    if not (
        user.account_type == CustomUser.AccountType.ORGANIZATION
        and user.is_active and user.email_verified_at is not None
        and not user.is_staff and not user.is_superuser
        and user.role == CustomUser.Role.ADMIN and user.organization_id
    ):
        raise PermissionDenied("Organization administrator access is required.")
    organization = Organization.objects.select_for_update().get(pk=user.organization_id)
    if not organization.is_active or not Subscription.objects.valid().filter(organization=organization).exists():
        raise PermissionDenied("An active organization and valid subscription are required.")
    return user, organization


@transaction.atomic
def create_invitation(*, actor, email, role):
    user, organization = _authorized_organization(actor)
    email = CustomUser.objects.normalize_email(email)
    if role not in CustomUser.Role.values:
        raise ValidationError({"role": "Select a valid organization role."})
    if CustomUser.objects.filter(email__iexact=email).exists():
        raise ValidationError({"email": "This email already has an account."})
    now = timezone.now()
    # Expired pending rows must not prevent a fresh invitation. Keep their history.
    Invitation.objects.filter(
        organization=organization, email__iexact=email,
        status=Invitation.Status.PENDING, expires_at__lte=now,
    ).update(status=Invitation.Status.CANCELED)
    if Invitation.objects.filter(
        organization=organization, email__iexact=email, status=Invitation.Status.PENDING,
    ).exists():
        raise ValidationError({"email": "A pending invitation already exists."})
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        organization=organization, invited_by=user, email=email, role=role,
        token_hash=sha256(token.encode()).hexdigest(),
        expires_at=now + timedelta(seconds=settings.INVITATION_TIMEOUT),
    )
    invitation.full_clean(exclude=["created_at"])
    invitation.save()
    # Match signup delivery: failure rolls back creation so the admin can retry.
    send_invitation_email(invitation, token)
    # Return the bearer token once; never persist or log it in plaintext.
    return invitation, token


@transaction.atomic
def cancel_invitation(*, actor, invitation_id):
    _, organization = _authorized_organization(actor)
    try:
        invitation = Invitation.objects.select_for_update().get(
            pk=invitation_id, organization=organization,
        )
    except Invitation.DoesNotExist:
        raise ValidationError("Invitation not found.") from None
    if invitation.status == Invitation.Status.PENDING:
        invitation.status = Invitation.Status.CANCELED
        invitation.save(update_fields=["status"])
    return invitation


def invitation_for_token(token):
    if not isinstance(token, str) or not token or len(token) > 256:
        raise ValidationError("Invalid or expired invitation.")
    try:
        return Invitation.objects.get(
            token_hash=sha256(token.encode()).hexdigest(),
            status=Invitation.Status.PENDING, expires_at__gt=timezone.now(),
        )
    except Invitation.DoesNotExist:
        raise ValidationError("Invalid or expired invitation.") from None


@transaction.atomic
def accept_invitation(*, token, first_name, last_name, password):
    invitation = invitation_for_token(token)
    # Use the same lock order as create/cancel; recheck the token after waiting.
    organization = Organization.objects.select_for_update().get(pk=invitation.organization_id)
    invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)
    if not invitation.is_pending:
        raise ValidationError("Invalid or expired invitation.")
    if not organization.is_active or not Subscription.objects.valid().filter(organization=organization).exists():
        raise ValidationError("An active organization and valid subscription are required.")
    user = CustomUser(
        email=invitation.email, organization=organization, role=invitation.role,
        first_name=first_name, last_name=last_name,
        is_active=True, email_verified_at=timezone.now(),
    )
    validate_password(password, user)
    user.set_password(password)
    user.full_clean()
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        raise ValidationError("Unable to accept this invitation.") from None
    invitation.status = Invitation.Status.ACCEPTED
    invitation.save(update_fields=["status"])
    return user
