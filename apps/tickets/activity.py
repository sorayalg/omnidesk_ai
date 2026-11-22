from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import ExtractIsoWeekDay, TruncDate, TruncMonth
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .workflow import with_workflow
from .models import Ticket, TicketAssignmentEvent, TicketMessage, TicketResolution


def week_period(request):
    zone = ZoneInfo(request.user.organization.timezone)
    try:
        chosen = date.fromisoformat(request.query_params['week']) if 'week' in request.query_params else timezone.localdate(timezone=zone)
        monday = chosen - timedelta(days=chosen.weekday())
        end = monday + timedelta(days=6)
        before = datetime.combine(end + timedelta(days=1), time.min, zone)
    except (ValueError, OverflowError):
        raise ValidationError('Choose a valid week.')
    return monday, end, datetime.combine(monday, time.min, zone), before, zone


def weekly_events(request):
    start, end, after, before, zone = week_period(request)
    assignments = TicketAssignmentEvent.objects.filter(ticket__organization_id=request.user.organization_id,
        assigned_at__gte=after, assigned_at__lt=before, assigned_to__isnull=False)
    resolutions = TicketResolution.objects.filter(ticket__organization_id=request.user.organization_id,
        resolved_at__gte=after, resolved_at__lt=before)
    return start, end, zone, assignments, resolutions


def weekly_team_data(request, member_ids):
    start, end, zone, events, _ = weekly_events(request)
    assigned = {row['assigned_to_id']: row['total'] for row in events.filter(assigned_to_id__in=member_ids)
        .values('assigned_to_id').annotate(total=Count('ticket_id', distinct=True))}
    weekend = {row['assigned_to_id']: row['total'] for row in events.filter(assigned_to_id__in=member_ids)
        .annotate(day=ExtractIsoWeekDay('assigned_at', tzinfo=zone)).filter(day__in=[6, 7])
        .values('assigned_to_id').annotate(total=Count('ticket_id', distinct=True))}
    pending = {row['assigned_to_id']: row['total'] for row in with_workflow(Ticket.objects.filter(organization_id=request.user.organization_id, assigned_to_id__in=member_ids)).filter(waiting_status='awaiting_support_reply')
        .values('assigned_to_id').annotate(total=Count('pk'))}
    first_incoming = TicketMessage.objects.filter(ticket_id=OuterRef('pk'), is_outbound=False).order_by('occurred_at', 'pk')
    incoming = Ticket.objects.filter(organization_id=request.user.organization_id).annotate(
        received=Subquery(first_incoming.values('occurred_at')[:1]))
    after = datetime.combine(start, time.min, zone)
    before = datetime.combine(end + timedelta(days=1), time.min, zone)
    weekend_incoming = incoming.filter(received__gte=after, received__lt=before).annotate(
        day=ExtractIsoWeekDay('received', tzinfo=zone)).filter(day__in=[6, 7]).count()
    return {'start': start, 'end': end,
        'assigned_tickets': events.values('ticket_id').distinct().count(),
        'weekend_incoming': weekend_incoming,
        'pending': with_workflow(Ticket.objects.filter(organization_id=request.user.organization_id)).filter(waiting_status='awaiting_support_reply').count(),
        'members': {pk: {'assigned_week': assigned.get(pk, 0), 'weekend_assignments': weekend.get(pk, 0),
                        'pending': pending.get(pk, 0)} for pk in member_ids}}


def member_activity(request, member):
    from .report_periods import report_events
    preset, start, end, zone, assignments, resolutions = report_events(request)
    assignments = assignments.filter(assigned_to=member)
    resolutions = resolutions.filter(resolved_by=member)
    current = with_workflow(Ticket.objects.filter(organization_id=request.user.organization_id, assigned_to=member))
    monthly = (end - start).days > 61
    def bucket(field):
        return TruncMonth(field, tzinfo=zone) if monthly else TruncDate(field, tzinfo=zone)
    daily_assigned = {row['day'].date() if monthly else row['day']: row['total'] for row in assignments.annotate(day=bucket('assigned_at'))
        .values('day').annotate(total=Count('ticket_id', distinct=True))}
    daily_resolved = {row['day'].date() if monthly else row['day']: row['total'] for row in resolutions.annotate(day=bucket('resolved_at'))
        .values('day').annotate(total=Count('ticket_id', distinct=True))}
    weekend = assignments.annotate(day=ExtractIsoWeekDay('assigned_at', tzinfo=zone)).filter(day__in=[6, 7])
    if monthly:
        first_index, last_index = start.year * 12 + start.month - 1, end.year * 12 + end.month - 1
        buckets = [date(index // 12, index % 12 + 1, 1) for index in range(first_index, last_index + 1)]
    else:
        buckets = [start + timedelta(days=index) for index in range((end - start).days + 1)]
    return {'member': {'id': member.pk, 'name': member.get_full_name().strip() or member.email,
                'email': member.email, 'role': member.role, 'is_active': member.is_active and member.email_verified_at is not None},
        'week_start': start, 'week_end': end, 'from': start, 'to': end, 'preset': preset,
        'today': timezone.localdate(timezone=zone), 'bucket': 'month' if monthly else 'day', 'timezone': str(zone),
        'summary': {'assigned_week': assignments.values('ticket_id').distinct().count(),
            'weekend_assignments': weekend.values('ticket_id').distinct().count(),
            'resolved_week': resolutions.values('ticket_id').distinct().count(),
            'pending': current.filter(waiting_status='awaiting_support_reply').count(),
            'assigned_open': current.exclude(status__in=['resolved', 'non_support']).count()},
        'daily': [{'date': day, 'weekend': not monthly and day.weekday() >= 5,
            'assigned': daily_assigned.get(day, 0), 'resolved': daily_resolved.get(day, 0)} for day in buckets]}
