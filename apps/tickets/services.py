import base64
from datetime import datetime, timedelta, timezone as dt_timezone
from email.message import EmailMessage
from email.utils import parseaddr, make_msgid
from html.parser import HTMLParser

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from .gmail import Gmail, encrypt
from .models import GmailMailbox, GmailImportIssue, Ticket, TicketMessage
from .access import lock_member


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in ("br", "p", "div"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def parse_message(raw):
    payload = raw.get("payload", {})
    headers = {h["name"].lower(): h["value"].replace("\r", "").replace("\n", " ")
               for h in payload.get("headers", [])}
    plain, html = [], []
    attachments = False

    def walk(part):
        nonlocal attachments
        if part.get("filename") or part.get("body", {}).get("attachmentId"):
            attachments = True
        elif part.get("mimeType") in ("text/plain", "text/html"):
            data = part.get("body", {}).get("data", "")
            decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")
            (plain if part["mimeType"] == "text/plain" else html).append(decoded)
        for child in part.get("parts", []):
            walk(child)
    walk(payload)
    body = "\n".join(plain)
    if not plain:
        parser = PlainText()
        parser.feed("\n".join(html))
        body = "".join(parser.parts)
    name, sender = parseaddr(headers.get("from", ""))
    validate_email(sender)
    return headers, name[:200], sender.lower(), body[:100000], len(body) > 100000, attachments


@transaction.atomic
def ingest(mailbox, raw):
    if set(raw.get("labelIds", [])) & {"DRAFT", "SPAM", "TRASH"}:
        return
    headers, name, sender, body, truncated, attachments = parse_message(raw)
    occurred = datetime.fromtimestamp(int(raw["internalDate"]) / 1000, dt_timezone.utc)
    if occurred < mailbox.connected_at:
        return
    # From headers can be forged; Gmail's SENT label is the outbound authority.
    outbound = "SENT" in raw.get("labelIds", [])
    ticket = Ticket.objects.select_for_update().filter(mailbox=mailbox, gmail_thread_id=raw["threadId"]).first()
    if ticket is None:
        if outbound:
            return
        ticket = Ticket.objects.create(organization=mailbox.organization, mailbox=mailbox,
            gmail_thread_id=raw["threadId"], subject=headers.get("subject", "(No subject)")[:998],
            customer_email=sender, customer_name=name, last_message_at=occurred)
    message = None
    if outbound and headers.get("message-id"):
        message = ticket.messages.filter(is_outbound=True, message_id=headers["message-id"]).first()
    if message:
        message.gmail_message_id = raw["id"]
        message.delivery = TicketMessage.Delivery.SENT
        message.save(update_fields=["gmail_message_id", "delivery"])
    else:
        message, created = TicketMessage.objects.get_or_create(ticket=ticket, gmail_message_id=raw["id"], defaults={
            "message_id": headers.get("message-id", "")[:998], "in_reply_to": headers.get("in-reply-to", "")[:998],
            "sender_email": sender, "body": body, "body_truncated": truncated,
            "has_attachments": attachments, "is_outbound": outbound,
            "delivery": "sent" if outbound else "received", "occurred_at": occurred})
        if not created:
            return
    if not outbound:
        from .screenshots import index_images
        index_images(ticket, message, raw.get("payload", {}))
    if outbound and ticket.first_replied_at is None:
        ticket.first_replied_at = occurred
    if ticket.status != "non_support" and occurred >= ticket.last_message_at and (not ticket.resolved_at or occurred > ticket.resolved_at):
        ticket.status = "first_replied" if outbound else "pending"
        ticket.resolved_at = None
    ticket.last_message_at = max(ticket.last_message_at, occurred)
    ticket.save()


def sync_mailbox(mailbox_id):
    # A row lock prevents two workers from advancing the same cursor concurrently.
    with transaction.atomic():
        mailbox = GmailMailbox.objects.select_for_update().get(pk=mailbox_id, is_active=True)
        gmail = Gmail(mailbox)
        now = timezone.now()
        reconcile = mailbox.last_reconciled_at is None or now - mailbox.last_reconciled_at >= timedelta(minutes=15)
        full_rescan = mailbox.last_reconciled_at is None
        ids, token, cursor = set(), None, mailbox.history_id
        ids.update(mailbox.import_issues.filter(next_retry_at__lte=now).values_list("gmail_message_id", flat=True)[:100])
        try:
            while True:
                result = gmail.call("history", params={"startHistoryId": mailbox.history_id,
                    "historyTypes": "messageAdded", "pageToken": token, "maxResults": 100})
                for history in result.get("history", []):
                    ids.update(item["message"]["id"] for item in history.get("messagesAdded", []))
                cursor = result.get("historyId", cursor)
                token = result.get("nextPageToken")
                if not token:
                    break
        except Exception as exc:
            if getattr(getattr(exc, "response", None), "status_code", None) != 404:
                raise
            cursor = gmail.profile()["historyId"]
            reconcile = True
            full_rescan = True
        if reconcile:
            token = None
            # First/reconnected scans cover the connection lifetime; later scans
            # overlap the last success to recover gaps independently of history.
            scan_after = mailbox.connected_at if full_rescan else max(
                mailbox.connected_at, min(now - timedelta(days=1), (mailbox.last_synced_at or mailbox.connected_at) - timedelta(hours=1)))
            while True:
                result = gmail.call("messages", params={"q": f"after:{int(scan_after.timestamp()) - 1}",
                    "pageToken": token, "maxResults": 100})
                ids.update(item["id"] for item in result.get("messages", []))
                token = result.get("nextPageToken")
                if not token:
                    break
        known = set(TicketMessage.objects.filter(ticket__mailbox=mailbox, gmail_message_id__in=ids).values_list("gmail_message_id", flat=True))
        mailbox.import_issues.filter(gmail_message_id__in=known).delete()
        ids.difference_update(known)
        messages = []
        for remote_id in ids:
            try:
                messages.append(gmail.call(f"messages/{remote_id}", params={"format": "full"}))
            except Exception as exc:
                # A message can be permanently deleted between history and fetch.
                if getattr(getattr(exc, "response", None), "status_code", None) not in (404, 410):
                    raise
                mailbox.import_issues.filter(gmail_message_id=remote_id).delete()
        for raw in sorted(messages, key=lambda item: int(item["internalDate"])):
            try:
                ingest(mailbox, raw)
            except (ValidationError, ValueError, TypeError, KeyError, OverflowError):
                issue, created = GmailImportIssue.objects.get_or_create(mailbox=mailbox, gmail_message_id=raw["id"],
                    defaults={"next_retry_at": now + timedelta(hours=1)})
                if not created:
                    issue.attempts += 1
                    issue.next_retry_at = now + timedelta(hours=1)
                    issue.save(update_fields=["attempts", "next_retry_at"])
            else:
                mailbox.import_issues.filter(gmail_message_id=raw["id"]).delete()
        mailbox.history_id = cursor
        mailbox.last_synced_at = timezone.now()
        mailbox.sync_error = ""
        mailbox.consecutive_failures = 0
        mailbox.next_retry_at = None
        if reconcile:
            mailbox.last_reconciled_at = timezone.now()
        mailbox.encrypted_credentials = encrypt(gmail.credentials)
        mailbox.save()


def reply(ticket, actor, body, request_id):
    with transaction.atomic():
        actor = lock_member(actor)
        if actor.role == "engineer":
            raise ValidationError("Engineers cannot send customer email.")
        ticket = Ticket.objects.select_for_update(of=("self",)).select_related("mailbox").get(pk=ticket.pk)
        if ticket.organization_id != actor.organization_id:
            raise ValidationError("Ticket unavailable.")
        existing = TicketMessage.objects.filter(request_id=request_id).first()
        if existing:
            if existing.ticket_id != ticket.pk or existing.agent_id != actor.pk or existing.body != body:
                raise ValidationError("Request identifier already used.")
            return existing
        if not ticket.mailbox.is_active:
            raise ValidationError("Mailbox disconnected.")
        message = TicketMessage.objects.create(ticket=ticket, request_id=request_id,
            message_id=make_msgid(domain="omnidesk.local"), sender_email=ticket.mailbox.email,
            body=body, is_outbound=True, delivery="sending", occurred_at=timezone.now(), agent=actor)
    email = EmailMessage()
    email["From"] = ticket.mailbox.email
    email["To"] = ticket.customer_email
    email["Subject"] = ticket.subject
    email["Message-ID"] = message.message_id
    parent = ticket.messages.exclude(message_id="").exclude(pk=message.pk).order_by("-occurred_at").first()
    if parent:
        email["In-Reply-To"] = parent.message_id
        email["References"] = parent.message_id
    email.set_content(body)
    try:
        result = Gmail(ticket.mailbox).send(ticket.gmail_thread_id, email.as_bytes())
        remote_id = result["id"]
    except Exception:
        TicketMessage.objects.filter(pk=message.pk, delivery="sending").update(delivery="uncertain")
    else:
        with transaction.atomic():
            locked = Ticket.objects.select_for_update().get(pk=ticket.pk)
            TicketMessage.objects.filter(pk=message.pk).update(gmail_message_id=remote_id, delivery="sent")
            if locked.first_replied_at is None:
                locked.first_replied_at = message.occurred_at
            if locked.last_message_at <= message.occurred_at:
                locked.status, locked.resolved_at = "first_replied", None
                locked.last_message_at = message.occurred_at
            locked.save()
    message.refresh_from_db()
    return message
