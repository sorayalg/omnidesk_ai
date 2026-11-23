from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Min, Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import CustomUser
from .models import Ticket, TicketResolution
from .activity import weekly_team_data


def period(request):
    zone = ZoneInfo(request.user.organization.timezone)
    today = timezone.localdate(timezone=zone)
    try:
        start = date.fromisoformat(request.query_params.get("from", (today - timedelta(days=29)).isoformat()))
        end = date.fromisoformat(request.query_params.get("to", today.isoformat()))
        if start > end or (end - start).days > 365:
            raise ValueError
        after = datetime.combine(start, time.min, zone)
        before = datetime.combine(end + timedelta(days=1), time.min, zone)
    except (ValueError, OverflowError):
        raise ValidationError("Choose a valid date range of at most 366 days.")
    return start, end, after, before


def page_number(request):
    try:
        page = int(request.query_params.get("page", 1))
        if page < 1 or page > 1000000:
            raise ValueError
        return page
    except ValueError:
        raise ValidationError("Invalid page.")


def organization_members(organization_id):
    return CustomUser.objects.filter(organization_id=organization_id,
        account_type=CustomUser.AccountType.ORGANIZATION, is_staff=False, is_superuser=False)


def analytics_data(request):
    start, end, after, before = period(request)
    org = request.user.organization_id
    tickets = Ticket.objects.filter(organization_id=org)
    open_tickets = tickets.exclude(status__in=["resolved", "non_support"])
    events = TicketResolution.objects.filter(ticket__organization_id=org,
        resolved_at__gte=after, resolved_at__lt=before)
    members = organization_members(org).order_by("first_name", "last_name", "email", "pk")
    page = page_number(request)
    rows = list(members[(page - 1) * 25:page * 25])
    ids = [member.pk for member in rows]
    weekly = weekly_team_data(request, ids)
    assigned = {row["assigned_to_id"]: row for row in open_tickets.filter(assigned_to_id__in=ids)
        .values("assigned_to_id").annotate(total=Count("pk"), since=Min("assigned_at"))}
    resolved = {row["resolved_by_id"]: row for row in events.filter(resolved_by_id__in=ids)
        .values("resolved_by_id").annotate(total=Count("ticket_id", distinct=True), last=Max("resolved_at"))}
    return {"from": start, "to": end, "timezone": request.user.organization.timezone,
        "page": page, "count": members.count(), "week": {key: value for key, value in weekly.items() if key != "members"},
        "tracking_since": TicketResolution.objects.filter(ticket__organization_id=org).aggregate(since=Min("resolved_at"))["since"],
        "summary": {"assigned_open": open_tickets.filter(assigned_to__isnull=False).count(),
            "unassigned_open": open_tickets.filter(assigned_to__isnull=True).count(),
            "resolved_tickets": events.values("ticket_id").distinct().count(),
            "unattributed_resolved": tickets.filter(status="resolved", resolutions__isnull=True,
                resolved_at__gte=after, resolved_at__lt=before).count()},
        "results": [{"id": member.pk, "name": member.get_full_name().strip() or member.email,
            **weekly['members'][member.pk],
            "email": member.email, "is_active": member.is_active and member.email_verified_at is not None,
            "assigned_open": assigned.get(member.pk, {}).get("total", 0),
            "assigned_since": assigned.get(member.pk, {}).get("since"),
            "resolved_tickets": resolved.get(member.pk, {}).get("total", 0),
            "last_resolved_at": resolved.get(member.pk, {}).get("last")} for member in rows]}
