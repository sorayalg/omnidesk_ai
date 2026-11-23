"""Organization-scoped member changes serialized on the organization row."""
from functools import partial
import uuid
from django.utils import timezone

from django.db import transaction

from .models import CustomUser
from .organization_access import lock_admin_organization
from .presence import clear_member_presence


class MemberChangeError(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


@transaction.atomic
def update_member(*, actor, member_id, role=None, is_active=None):
    # Every member change takes this lock first, so concurrent demotions cannot
    # both count the other administrator and leave no active administrator.
    _, organization = lock_admin_organization(actor)
    member = CustomUser.objects.select_for_update().filter(
        pk=member_id, organization=organization, account_type=CustomUser.AccountType.ORGANIZATION,
        is_staff=False, is_superuser=False, removed_at__isnull=True,
    ).first()
    if member is None:
        raise MemberChangeError("member_not_found", "Member not found.")
    if role is None and is_active is None:
        raise MemberChangeError("empty_changes", "Provide a role or account activation change.")
    if role is not None and role not in CustomUser.Role.values:
        raise MemberChangeError("invalid_role", "Select a valid organization role.")
    if is_active is not None and type(is_active) is not bool:
        raise MemberChangeError("invalid_activation", "Account activation must be a boolean.")
    new_role = member.role if role is None else role
    new_active = member.is_active if is_active is None else is_active
    if new_active and member.email_verified_at is None:
        raise MemberChangeError("unverified_account", "Verify the member's email before activation.")
    if new_role == CustomUser.Role.ADMIN and member.role != CustomUser.Role.ADMIN and (
        not new_active or member.email_verified_at is None
    ):
        raise MemberChangeError("ineligible_admin", "Only an active, verified member can become an administrator.")
    removes_active_admin = (
        member.role == CustomUser.Role.ADMIN and member.is_active and member.email_verified_at is not None
        and (new_role != CustomUser.Role.ADMIN or not new_active)
    )
    if removes_active_admin and not CustomUser.objects.filter(
        organization=organization, account_type=CustomUser.AccountType.ORGANIZATION,
        role=CustomUser.Role.ADMIN, is_active=True, email_verified_at__isnull=False,
        is_staff=False, is_superuser=False,
    ).exclude(pk=member.pk).exists():
        raise MemberChangeError("last_admin", "Keep at least one active, verified administrator in the organization.")
    member.role, member.is_active = new_role, new_active
    fields = ["role", "is_active"]
    if is_active is False:
        old_version = member.session_version
        member.session_version += 1
        fields.append("session_version")
        # Old presence cannot reappear after reactivation, even during a Redis outage.
        transaction.on_commit(partial(clear_member_presence, organization.pk, member.pk, old_version))
    member.full_clean()
    member.save(update_fields=fields)
    return member


@transaction.atomic
def remove_member(*, actor, member_id):
    actor, organization = lock_admin_organization(actor)
    member = CustomUser.objects.select_for_update().filter(pk=member_id, organization=organization, account_type=CustomUser.AccountType.ORGANIZATION, is_staff=False, is_superuser=False, removed_at__isnull=True).first()
    if member is None:
        raise MemberChangeError("member_not_found", "Member not found.")
    if member.pk == actor.pk:
        raise MemberChangeError("remove_self", "You cannot remove your own account.")
    if member.role == CustomUser.Role.ADMIN and member.is_active and member.email_verified_at and not CustomUser.objects.filter(organization=organization, account_type=CustomUser.AccountType.ORGANIZATION, role=CustomUser.Role.ADMIN, is_active=True, email_verified_at__isnull=False, is_staff=False, is_superuser=False, removed_at__isnull=True).exclude(pk=member.pk).exists():
        raise MemberChangeError("last_admin", "Keep at least one active administrator.")
    old_version = member.session_version
    member.email = f"removed-{uuid.uuid4().hex}@invalid.example"
    member.is_active = False
    member.removed_at = timezone.now()
    member.session_version += 1
    member.set_unusable_password()
    member.save(update_fields=["email", "is_active", "removed_at", "session_version", "password"])
    from apps.calendar.models import GoogleCalendarConnection
    GoogleCalendarConnection.objects.filter(owner=member).delete()
    transaction.on_commit(partial(clear_member_presence, organization.pk, member.pk, old_version))
