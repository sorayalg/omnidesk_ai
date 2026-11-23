from zoneinfo import ZoneInfo
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import APIException
from apps.organizations.models import Organization
from .models import AIQuota, AIUsageDay, AIRequestLog


class AIQuotaExceeded(APIException):
    status_code = 429
    default_code = "ai_quota_exceeded"


def reserve(ticket, actor, purpose, provider, model):
    with transaction.atomic():
        org = Organization.objects.select_for_update().get(pk=ticket.organization_id)
        quota, _ = AIQuota.objects.get_or_create(organization=org)
        day = timezone.localdate(timezone=ZoneInfo(org.timezone))
        usage, _ = AIUsageDay.objects.get_or_create(organization=org, day=day)
        if usage.requests >= quota.daily_limit:
            raise AIQuotaExceeded({"code": "ai_quota_exceeded", "detail": "Your organization's daily AI limit has been reached. You can continue writing manually."})
        usage.requests += 1
        usage.save(update_fields=["requests"])
        return AIRequestLog.objects.create(usage_day=usage, ticket=ticket, requested_by=actor,
            purpose=purpose, provider=provider, model=model)


def summary(org):
    day = timezone.localdate(timezone=ZoneInfo(org.timezone))
    quota = AIQuota.objects.filter(organization=org).first()
    limit = quota.daily_limit if quota else 100
    usage = AIUsageDay.objects.filter(organization=org, day=day).first()
    counts = AIRequestLog.objects.filter(usage_day=usage).aggregate(
        successful=Count("pk", filter=Q(status="success")), failed=Count("pk", filter=Q(status="failed")),
        input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens")) if usage else {}
    used = usage.requests if usage else 0
    return {"day": day, "timezone": org.timezone, "limit": limit, "used": used, "remaining": max(0, limit-used),
        **{key: counts.get(key) or 0 for key in ("successful", "failed", "input_tokens", "output_tokens")}}
