import re
from zoneinfo import ZoneInfo
from django.db.models import Case, When, Value, IntegerField, OuterRef, Subquery, F, Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from .models import EngineeringReadReceipt, EngineeringActivity

STATUSES = ("pending", "queued", "in_progress", "resolved")
PRIORITIES = ("low", "normal", "high", "urgent")


def annotate_reads(query, user):
    receipts = EngineeringReadReceipt.objects.filter(ticket_id=OuterRef("pk"), user=user)
    return query.annotate(seen_revision=Coalesce(Subquery(receipts.values("revision")[:1]), Value(0, output_field=IntegerField())),
        priority_rank=Case(When(priority="urgent", then=Value(4)), When(priority="high", then=Value(3)), When(priority="normal", then=Value(2)), default=Value(1), output_field=IntegerField()))


def ordered(query):
    return query.order_by("-priority_rank", "queue_position", F("due_date").asc(nulls_last=True), "created_at", "pk")


def mark_read(ticket, user, revision):
    row, _ = EngineeringReadReceipt.objects.get_or_create(ticket=ticket, user=user)
    if revision >= row.revision:
        row.revision = min(revision, ticket.revision)
        row.read_at = timezone.now()
        row.save(update_fields=["revision", "read_at"])
    return row


def touch(ticket, actor, kind, changes=None):
    actor_has_read = EngineeringReadReceipt.objects.filter(ticket=ticket, user=actor, revision__gte=ticket.revision).exists()
    ticket.revision += 1
    ticket.save(update_fields=["revision", "updated_at"])
    EngineeringActivity.objects.create(ticket=ticket, actor=actor, kind=kind, changes=changes or {})
    if actor_has_read:
        mark_read(ticket, actor, ticket.revision)


def filter_rows(query, request):
    search = request.query_params.get("q", "").strip()[:200]
    if search:
        match = re.fullmatch(r"(?:ticket\s*)?#?(\d+)", search, re.IGNORECASE)
        if match:
            number = int(match.group(1))
            if number > 9223372036854775807: return query.none()
            query = query.filter(support_ticket_id=number)
        else:
            query = query.filter(Q(support_ticket__subject__icontains=search) | Q(description__icontains=search) |
                Q(result__icontains=search) | Q(support_ticket__customer_name__icontains=search) |
                Q(support_ticket__customer_company__icontains=search) | Q(support_ticket__customer_email__icontains=search) |
                Q(comments__body__icontains=search) | Q(updates__body__icontains=search)).distinct()
    if request.query_params.get("mine") == "1": query = query.filter(assigned_to=request.user)
    assignee = request.query_params.get("assignee")
    if assignee:
        from rest_framework.exceptions import ValidationError
        if assignee == "unassigned": query = query.filter(assigned_to__isnull=True)
        else:
            try: query = query.filter(assigned_to_id=int(assignee))
            except ValueError: raise ValidationError("Invalid assignee.")
    if request.query_params.get("unread") == "1": query = query.filter(revision__gt=F("seen_revision"))
    label = request.query_params.get("label")
    if label:
        try: query = query.filter(labels__id=int(label))
        except ValueError:
            from rest_framework.exceptions import ValidationError
            raise ValidationError("Invalid label.")
    priority = request.query_params.get("priority")
    if priority in PRIORITIES: query = query.filter(priority=priority)
    return query
