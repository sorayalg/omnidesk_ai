"""Shared mutation authorization. Call only inside a database transaction."""
from django.core.exceptions import PermissionDenied

from apps.organizations.models import Organization
from apps.subscriptions.models import Subscription
from .models import CustomUser


def lock_admin_organization(actor):
    organization_id = CustomUser.objects.filter(pk=actor.pk).values_list("organization_id", flat=True).first()
    if organization_id is None:
        raise PermissionDenied("Organization administrator access is required.")
    organization = Organization.objects.select_for_update().filter(pk=organization_id).first()
    user = CustomUser.objects.select_for_update().filter(pk=actor.pk).first()
    # Re-read privileges after acquiring the organization lock: the caller may
    # have waited behind a role change or account deactivation.
    if not (
        organization and user and organization.is_active
        and user.organization_id == organization.pk
        and user.account_type == CustomUser.AccountType.ORGANIZATION
        and user.is_active and user.email_verified_at is not None
        and not user.is_staff and not user.is_superuser and user.role == CustomUser.Role.ADMIN
        and Subscription.objects.valid().filter(organization=organization).exists()
    ):
        raise PermissionDenied("Organization administrator access is required.")
    return user, organization
