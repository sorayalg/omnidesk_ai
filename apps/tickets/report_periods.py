from calendar import monthrange
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .activity import week_period


def activity_period(request):
    zone = ZoneInfo(request.user.organization.timezone)
    today = timezone.localdate(timezone=zone)
    preset = request.query_params.get('preset', 'week')
    try:
        if preset in ('week', 'this_week', 'previous_week'):
            start, end, _, _, _ = week_period(request)
            if preset == 'this_week':
                start = today - timedelta(days=today.weekday())
                end = start + timedelta(days=6)
            elif preset == 'previous_week':
                start = today - timedelta(days=today.weekday() + 7)
                end = start + timedelta(days=6)
        elif preset in ('month', 'this_month', 'previous_month'):
            year = int(request.query_params.get('year', today.year))
            month = int(request.query_params.get('month', today.month))
            if preset == 'this_month':
                year, month = today.year, today.month
            elif preset == 'previous_month':
                previous = today.replace(day=1) - timedelta(days=1)
                year, month = previous.year, previous.month
            start, end = date(year, month, 1), date(year, month, monthrange(year, month)[1])
        elif preset in ('year', 'this_year'):
            year = today.year if preset == 'this_year' else int(request.query_params.get('year', today.year))
            start, end = date(year, 1, 1), date(year, 12, 31)
        elif preset == 'custom':
            start, end = date.fromisoformat(request.query_params.get('from', '')), date.fromisoformat(request.query_params.get('to', ''))
        else:
            raise ValueError
        if start > end or (end - start).days > 365:
            raise ValueError
        after = datetime.combine(start, time.min, zone)
        before = datetime.combine(end + timedelta(days=1), time.min, zone)
    except (ValueError, OverflowError, TypeError):
        raise ValidationError('Choose a valid reporting period of up to 366 days.')
    return preset, start, end, after, before, zone


def report_events(request):
    from .models import TicketAssignmentEvent, TicketResolution
    preset, start, end, after, before, zone = activity_period(request)
    assignments = TicketAssignmentEvent.objects.filter(ticket__organization_id=request.user.organization_id,
        assigned_at__gte=after, assigned_at__lt=before, assigned_to__isnull=False)
    resolutions = TicketResolution.objects.filter(ticket__organization_id=request.user.organization_id,
        resolved_at__gte=after, resolved_at__lt=before)
    return preset, start, end, zone, assignments, resolutions
