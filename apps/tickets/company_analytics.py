from datetime import datetime
from zoneinfo import ZoneInfo

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Min, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce, ExtractIsoWeekDay, TruncMonth
from django.utils import timezone

from .analytics import organization_members, page_number
from .models import GmailMailbox, Ticket, TicketAssignmentEvent, TicketMessage, TicketResolution
from .sync_health import mailbox_health
from .workflow import with_workflow, workflow_counts
from .ai_usage import summary as ai_usage_summary


def company_analytics(request):
    org = request.user.organization_id
    zone = ZoneInfo(request.user.organization.timezone)
    first = TicketMessage.objects.filter(ticket_id=OuterRef('pk'), is_outbound=False).order_by('occurred_at', 'pk')
    tickets = Ticket.objects.filter(organization_id=org).annotate(received=Coalesce(Subquery(first.values('occurred_at')[:1]), F('created_at')))
    statuses = {value: 0 for value in Ticket.Status.values}
    statuses.update({row['status']: row['total'] for row in tickets.values('status').annotate(total=Count('pk'))})
    total = sum(statuses.values())
    support_total = total - statuses['non_support']
    tickets = tickets.exclude(status='non_support')
    tickets = with_workflow(tickets)
    waiting = workflow_counts(tickets)
    open_rows = tickets.exclude(status='resolved')
    assignments = TicketAssignmentEvent.objects.filter(ticket__organization_id=org, assigned_to__isnull=False)
    resolutions = TicketResolution.objects.filter(ticket__organization_id=org).exclude(ticket__status='non_support')
    members = organization_members(org).order_by('first_name', 'last_name', 'email', 'pk')
    page = page_number(request)
    rows = list(members[(page - 1) * 25:page * 25])
    ids = [member.pk for member in rows]
    assigned = {r['assigned_to_id']: r['total'] for r in assignments.filter(assigned_to_id__in=ids).values('assigned_to_id').annotate(total=Count('ticket_id', distinct=True))}
    weekend = {r['assigned_to_id']: r['total'] for r in assignments.filter(assigned_to_id__in=ids).annotate(day=ExtractIsoWeekDay('assigned_at', tzinfo=zone)).filter(day__in=[6, 7]).values('assigned_to_id').annotate(total=Count('ticket_id', distinct=True))}
    workload = {r['assigned_to_id']: r for r in open_rows.filter(assigned_to_id__in=ids).values('assigned_to_id').annotate(total=Count('pk'), since=Min('assigned_at'))}
    resolved = {r['resolved_by_id']: r['total'] for r in resolutions.filter(resolved_by_id__in=ids).values('resolved_by_id').annotate(total=Count('ticket_id', distinct=True))}
    avg_response = tickets.filter(first_replied_at__gte=F('received')).aggregate(value=Avg(ExpressionWrapper(F('first_replied_at') - F('received'), output_field=DurationField())))['value']
    today = timezone.localdate(timezone=zone)
    first_month_index = today.year * 12 + today.month - 1 - 11
    months = [(index // 12, index % 12 + 1) for index in range(first_month_index, first_month_index + 12)]
    since = datetime(months[0][0], months[0][1], 1, tzinfo=zone)
    incoming = {(r['month'].year, r['month'].month): r['total'] for r in tickets.filter(received__gte=since).annotate(month=TruncMonth('received', tzinfo=zone)).values('month').annotate(total=Count('pk'))}
    completed = {(r['month'].year, r['month'].month): r['total'] for r in resolutions.filter(resolved_at__gte=since).annotate(month=TruncMonth('resolved_at', tzinfo=zone)).values('month').annotate(total=Count('ticket_id', distinct=True))}
    mailboxes = GmailMailbox.objects.filter(organization_id=org).annotate(total=Count('tickets'),
        pending=Count('tickets', filter=Q(tickets__status='pending')), resolved=Count('tickets', filter=Q(tickets__status='resolved')))
    pending_by_mailbox = {row["mailbox_id"]: row["total"] for row in tickets.filter(waiting_status="awaiting_support_reply").values("mailbox_id").annotate(total=Count("pk"))}
    oldest_pending = tickets.filter(waiting_status='awaiting_support_reply').aggregate(value=Min('received'))['value']
    return {'ai_usage': ai_usage_summary(request.user.organization), 'scope': 'all_time', 'timezone': str(zone), 'page': page, 'count': members.count(),
        'summary': {'total': total, **statuses, **{key: waiting[key] for key in ('awaiting_support_reply', 'awaiting_engineering_reply', 'awaiting_customer_reply')},
            'engineering_resolved': tickets.filter(engineering_tickets__status='resolved').values('pk').distinct().count(),
            'assigned_open': open_rows.filter(assigned_to__isnull=False).count(),
            'unassigned_open': open_rows.filter(assigned_to__isnull=True).count(),
            'weekend_incoming': tickets.annotate(day=ExtractIsoWeekDay('received', tzinfo=zone)).filter(day__in=[6, 7]).count(),
            'reopened': tickets.exclude(status='resolved').filter(resolutions__isnull=False).values('pk').distinct().count(),
            'resolved_rate': round(statuses['resolved'] * 100 / support_total, 1) if support_total else 0,
            'average_first_response_seconds': avg_response.total_seconds() if avg_response is not None else None,
            'oldest_pending_at': oldest_pending,
            'unattributed_resolved': tickets.filter(status='resolved', resolutions__isnull=True).count()},
        'monthly': [{'month': f'{year:04d}-{month:02d}', 'incoming': incoming.get((year, month), 0), 'resolved': completed.get((year, month), 0)} for year, month in months],
        'results': [{'id': member.pk, 'name': member.get_full_name().strip() or member.email, 'email': member.email,
            'is_active': member.is_active and member.email_verified_at is not None,
            'assigned_total': assigned.get(member.pk, 0), 'weekend_total': weekend.get(member.pk, 0),
            'assigned_open': workload.get(member.pk, {}).get('total', 0), 'assigned_since': workload.get(member.pk, {}).get('since'),
            'resolved_total': resolved.get(member.pk, 0)} for member in rows],
        'mailboxes': [{'id': mailbox.pk, 'email': mailbox.email, 'is_active': mailbox.is_active, 'sync_error': mailbox.sync_error,
            'health': mailbox_health(mailbox),
            'last_synced_at': mailbox.last_synced_at, 'total': mailbox.total, 'pending': pending_by_mailbox.get(mailbox.pk, 0), 'resolved': mailbox.resolved} for mailbox in mailboxes]}
