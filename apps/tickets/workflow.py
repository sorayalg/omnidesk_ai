from django.db.models import BooleanField, Case, CharField, Exists, F, OuterRef, Q, Subquery, Value, When
from .models import EngineeringTicket, TicketMessage

WAITING = ("awaiting_support_reply", "awaiting_engineering_reply", "awaiting_customer_reply")


def with_workflow(query):
    messages = TicketMessage.objects.filter(ticket_id=OuterRef("pk"), delivery__in=["received", "sent"]).order_by("-occurred_at", "-pk")
    engineering = EngineeringTicket.objects.filter(support_ticket_id=OuterRef("pk"))
    return query.annotate(
        workflow_last_at=Subquery(messages.values("occurred_at")[:1]),
        workflow_outbound=Subquery(messages.values("is_outbound")[:1], output_field=BooleanField()),
        workflow_engineering_open=Exists(engineering.exclude(status="resolved")),
        workflow_engineering_done=Subquery(engineering.filter(status="resolved").values("resolved_at")[:1]),
    ).annotate(waiting_status=Case(
        When(status__in=["resolved", "non_support"], then=F("status")),
        When(workflow_engineering_open=True, then=Value("awaiting_engineering_reply")),
        When(Q(workflow_engineering_done__isnull=False) & (Q(workflow_last_at__isnull=True) | Q(workflow_engineering_done__gte=F("workflow_last_at"))), then=Value("awaiting_support_reply")),
        When(workflow_outbound=True, then=Value("awaiting_customer_reply")),
        When(workflow_last_at__isnull=True, status="first_replied", then=Value("awaiting_customer_reply")),
        default=Value("awaiting_support_reply"), output_field=CharField()))


def workflow_counts(query):
    from django.db.models import Count
    counts = {key: 0 for key in WAITING}
    counts.update({item["waiting_status"]: item["total"] for item in with_workflow(query).values("waiting_status").annotate(total=Count("pk"))})
    return counts
