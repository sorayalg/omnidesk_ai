from types import SimpleNamespace
from django.core.exceptions import PermissionDenied
from apps.accounts.models import CustomUser
from apps.accounts.permissions import HasActiveOrganization
from apps.organizations.models import Organization


def lock_member(actor):
    """Call inside atomic; use the same organization lock as member management."""
    Organization.objects.select_for_update().get(pk=actor.organization_id)
    fresh = CustomUser.objects.select_for_update().get(pk=actor.pk)
    if fresh.organization_id != actor.organization_id or not HasActiveOrganization().has_permission(SimpleNamespace(user=fresh), None):
        raise PermissionDenied
    return fresh
