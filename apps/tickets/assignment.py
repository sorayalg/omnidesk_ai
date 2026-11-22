from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from apps.accounts.models import CustomUser
from .access import lock_member
from .models import Ticket, TicketAssignmentEvent


class AssignmentConflict(Exception):
    pass


def eligible_members(organization_id):
    return CustomUser.objects.filter(organization_id=organization_id, is_active=True,
        email_verified_at__isnull=False, is_staff=False, is_superuser=False,
        account_type=CustomUser.AccountType.ORGANIZATION, role__in=[CustomUser.Role.ADMIN, CustomUser.Role.MANAGER, CustomUser.Role.AGENT])


@transaction.atomic
def assign_ticket(actor, ticket_id, target_id, expected_version):
    actor = lock_member(actor)
    if actor.role == CustomUser.Role.ENGINEER:
        raise PermissionDenied("Support staff manage support assignments.")
    ticket = Ticket.objects.select_for_update().filter(pk=ticket_id, organization_id=actor.organization_id).first()
    if ticket is None:
        raise Http404
    if ticket.assignment_version != expected_version:
        raise AssignmentConflict
    if actor.role == CustomUser.Role.AGENT:
        if target_id not in (None, actor.pk):
            raise PermissionDenied
        if ticket.assigned_to_id not in (None, actor.pk):
            raise AssignmentConflict
    target = None
    if target_id is not None:
        target = eligible_members(actor.organization_id).filter(pk=target_id).first()
        if target is None:
            raise ValidationError("Choose an active organization member.")
    if ticket.assigned_to_id != target_id:
        now = timezone.now()
        ticket.assigned_to = target
        ticket.assigned_at = now if target else None
        ticket.assignment_version += 1
        ticket.save(update_fields=["assigned_to", "assigned_at", "assignment_version"])
        TicketAssignmentEvent.objects.create(ticket=ticket, assigned_to=target, assigned_by=actor,
            assigned_at=now, version=ticket.assignment_version)
    return ticket
