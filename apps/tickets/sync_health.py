from datetime import timedelta

from cryptography.fernet import InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from google.auth.exceptions import RefreshError, TransportError
from requests.exceptions import ConnectionError, Timeout

from .models import GmailMailbox


def error_code(exc):
    if isinstance(exc, RefreshError):
        return "network_error" if exc.retryable else "auth_required"
    if isinstance(exc, (TransportError, ConnectionError, Timeout, TimeoutError)):
        return "network_error"
    if isinstance(exc, InvalidToken):
        return "configuration_error"
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status == 401:
        return "auth_required"
    if status == 429:
        return "rate_limited"
    if status == 403:
        try:
            reasons = {item.get("reason") for item in response.json().get("error", {}).get("errors", [])}
        except (ValueError, TypeError, AttributeError):
            reasons = set()
        return "rate_limited" if reasons & {"rateLimitExceeded", "userRateLimitExceeded", "dailyLimitExceeded"} else "access_denied"
    if status is not None and status >= 500:
        return "provider_error"
    return "processing_error"


def mailbox_health(mailbox, now=None):
    now = now or timezone.now()
    if not mailbox.is_active:
        return "disconnected"
    if mailbox.sync_error in ("auth_required", "access_denied"):
        return "reconnect_required"
    if mailbox.sync_error:
        return "retrying"
    if mailbox.last_synced_at is None:
        return "starting" if now - mailbox.connected_at < timedelta(minutes=3) else "stale"
    return "stale" if now - mailbox.last_synced_at > timedelta(minutes=3) else "healthy"


def run_sync(mailbox_id, force=False):
    from .services import sync_mailbox
    now = timezone.now()
    mailbox = GmailMailbox.objects.filter(pk=mailbox_id, is_active=True).first()
    if mailbox is None or (not force and mailbox.next_retry_at and mailbox.next_retry_at > now):
        return None
    version = mailbox.connection_version
    GmailMailbox.objects.filter(pk=mailbox_id, connection_version=version, is_active=True).update(last_attempt_at=now)
    try:
        sync_mailbox(mailbox_id)
    except Exception as exc:
        code = error_code(exc)
        with transaction.atomic():
            current = GmailMailbox.objects.select_for_update().get(pk=mailbox_id)
            # A failed attempt must not overwrite a newer connection or success.
            if not current.is_active or current.connection_version != version or (current.last_synced_at and current.last_synced_at > now):
                return None
            current.consecutive_failures += 1
            delay = min(900, settings.GMAIL_SYNC_INTERVAL * 2 ** min(current.consecutive_failures - 1, 6))
            if code in ("auth_required", "access_denied", "configuration_error"):
                delay = 900
            current.sync_error = code
            current.next_retry_at = timezone.now() + timedelta(seconds=delay)
            current.save(update_fields=["consecutive_failures", "sync_error", "next_retry_at"])
        return code
    return "ok"
