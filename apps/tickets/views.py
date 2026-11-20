import secrets
import time
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Substr
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from rest_framework.exceptions import ValidationError as APIValidationError
from rest_framework.response import Response

from apps.accounts.permissions import HasActiveOrganization, IsOrganizationAdmin
from apps.accounts.views import SessionAccountView
from apps.accounts.organization_access import lock_admin_organization
from . import gmail
from .models import GmailMailbox, Ticket, TicketMessage
from .services import reply
from .access import lock_member
from .assignment import AssignmentConflict, assign_ticket, eligible_members


def member_data(member):
    if member is None:
        return None
    return {"id": member.pk, "name": member.get_full_name().strip() or member.email,
            "email": member.email, "is_active": member.is_active and member.email_verified_at is not None}


def ticket_queryset():
    last = TicketMessage.objects.filter(ticket_id=OuterRef("pk"), is_outbound=True,
        delivery="sent").order_by("-occurred_at", "-pk")
    return Ticket.objects.select_related("mailbox", "assigned_to").annotate(
        preview=Substr(Subquery(TicketMessage.objects.filter(ticket_id=OuterRef("pk")).order_by("-occurred_at", "-pk").values("body")[:1]), 1, 160),
        last_reply_at=Subquery(last.values("occurred_at")[:1]),
        last_reply_agent_id=Subquery(last.values("agent_id")[:1]),
        last_reply_first_name=Subquery(last.values("agent__first_name")[:1]),
        last_reply_last_name=Subquery(last.values("agent__last_name")[:1]),
        last_reply_email=Subquery(last.values("agent__email")[:1]))


def ticket_data(ticket):
    return {"id": ticket.pk, "subject": ticket.subject, "customer_email": ticket.customer_email,
        "customer_name": ticket.customer_name, "status": ticket.status, "mailbox": ticket.mailbox.email,
        "preview": ticket.preview or "",
        "last_message_at": ticket.last_message_at, "first_replied_at": ticket.first_replied_at,
        "mailbox_active": ticket.mailbox.is_active, "gmail_thread_id": ticket.gmail_thread_id,
        "assigned_to": member_data(ticket.assigned_to), "assigned_at": ticket.assigned_at,
        "assignment_version": ticket.assignment_version,
        "last_reply": {"at": ticket.last_reply_at, "agent": {
            "id": ticket.last_reply_agent_id,
            "name": " ".join(filter(None, [ticket.last_reply_first_name, ticket.last_reply_last_name])).strip() or ticket.last_reply_email,
            "email": ticket.last_reply_email} if ticket.last_reply_agent_id else None} if ticket.last_reply_at else None}


def message_data(message):
    return {"id": message.pk, "body": message.body, "sender_email": message.sender_email,
        "is_outbound": message.is_outbound, "delivery": message.delivery,
        "occurred_at": message.occurred_at, "has_attachments": message.has_attachments,
        "body_truncated": message.body_truncated, "agent": member_data(message.agent)}


class TicketView(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get_ticket(self, request, pk):
        return get_object_or_404(ticket_queryset(), pk=pk,
                                 organization_id=request.user.organization_id)


class TicketList(TicketView):
    def get(self, request):
        tickets = Ticket.objects.filter(organization_id=request.user.organization_id)
        ownership = request.query_params.get("ownership", "all")
        if ownership == "mine":
            tickets = tickets.filter(assigned_to=request.user)
        elif ownership == "unassigned":
            tickets = tickets.filter(assigned_to__isnull=True)
        elif ownership != "all":
            raise APIValidationError("Invalid ownership filter.")
        counts = {key: 0 for key in Ticket.Status.values}
        counts.update({row["status"]: row["total"] for row in tickets.values("status").annotate(total=Count("pk"))})
        status = request.query_params.get("status", "pending")
        if status not in Ticket.Status.values:
            raise APIValidationError("Invalid status.")
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            raise APIValidationError("Invalid page.")
        rows = ticket_queryset().filter(pk__in=tickets.filter(status=status).values("pk")).order_by("-last_message_at", "-pk")
        offset = (page - 1) * 25
        return Response({"counts": counts, "count": counts[status], "page": page,
                         "results": [ticket_data(ticket) for ticket in rows[offset:offset + 25]]})


class TicketDetail(TicketView):
    def get(self, request, pk):
        ticket = self.get_ticket(request, pk)
        # Bound large threads; older messages can be paged by their primary key.
        before = request.query_params.get("before")
        messages = ticket.messages.select_related("agent")
        if before:
            try:
                messages = messages.filter(pk__lt=int(before))
            except ValueError:
                raise APIValidationError("Invalid cursor.")
        rows = list(messages.order_by("-pk")[:51])
        return Response({**ticket_data(ticket), "messages": [message_data(m) for m in reversed(rows[:50])],
                         "older_before": rows[49].pk if len(rows) > 50 else None})

    def patch(self, request, pk):
        if set(request.data) != {"status"} or request.data["status"] not in ("pending", "resolved"):
            raise APIValidationError("Choose pending or resolved.")
        with transaction.atomic():
            lock_member(request.user)
            ticket = self.get_ticket(request, pk)
            Ticket.objects.filter(pk=ticket.pk).update(status=request.data["status"],
                resolved_at=timezone.now() if request.data["status"] == "resolved" else None)
        return Response(status=204)


class TicketReply(TicketView):
    def post(self, request, pk):
        ticket = self.get_ticket(request, pk)
        if set(request.data) != {"body", "request_id"}:
            raise APIValidationError("Body and request_id are required.")
        body = request.data["body"]
        if not isinstance(body, str) or not body.strip() or len(body) > 20000:
            raise APIValidationError("Reply must contain between 1 and 20000 characters.")
        try:
            request_id = UUID(str(request.data["request_id"]))
            message = reply(ticket, request.user, body.strip(), request_id)
        except (ValidationError, ValueError):
            raise APIValidationError("Reply could not be submitted.")
        return Response(message_data(message), status=202 if message.delivery in ("sending", "uncertain") else 200)


class TicketAssignment(TicketView):
    def patch(self, request, pk):
        if not isinstance(request.data, dict) or set(request.data) != {"assigned_to", "expected_version"}:
            raise APIValidationError("Assignee and expected_version are required.")
        target, version = request.data["assigned_to"], request.data["expected_version"]
        if (target is not None and (type(target) is not int or target < 1)) or type(version) is not int or version < 0:
            raise APIValidationError("Invalid assignee or version.")
        try:
            assign_ticket(request.user, pk, target, version)
        except AssignmentConflict:
            return Response({"code": "assignment_conflict"}, status=409)
        except ValidationError:
            raise APIValidationError("Choose an active organization member.")
        return Response(ticket_data(self.get_ticket(request, pk)))


class TicketAssignees(TicketView):
    def get(self, request):
        return Response({"results": [member_data(member) for member in
            eligible_members(request.user.organization_id).order_by("first_name", "last_name", "email", "pk")]})


class MailboxList(TicketView):
    def get(self, request):
        rows = GmailMailbox.objects.filter(organization_id=request.user.organization_id)
        return Response({"configured": gmail.configured(), "results": [
            {"id": m.pk, "email": m.email, "is_active": m.is_active,
             "last_synced_at": m.last_synced_at, "sync_error": m.sync_error} for m in rows]})


class GmailConnect(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]

    def post(self, request):
        if not gmail.configured():
            return Response({"code": "gmail_not_configured"}, status=503)
        verifier = secrets.token_urlsafe(64)
        oauth = gmail.flow(verifier=verifier)
        url, state = oauth.authorization_url(access_type="offline", prompt="consent",
                                              include_granted_scopes="false")
        request.session["gmail_oauth"] = {"state": state, "verifier": verifier,
            "created": time.time(), "user": request.user.pk, "organization": request.user.organization_id}
        return Response({"url": url})


class GmailCallback(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]

    def get(self, request):
        pending = request.session.pop("gmail_oauth", {})
        state = request.query_params.get("state", "")
        valid = (pending and secrets.compare_digest(state, pending.get("state", ""))
            and time.time() - pending.get("created", 0) < 600 and pending.get("user") == request.user.pk
            and pending.get("organization") == request.user.organization_id)
        if not valid or "error" in request.query_params or not request.query_params.get("code"):
            return redirect("/dashboard/?gmail=failed#tickets")
        try:
            oauth = gmail.flow(state=state, verifier=pending["verifier"])
            oauth.fetch_token(code=request.query_params["code"], timeout=30)
            if not oauth.credentials.refresh_token:
                raise ValueError("Offline access required")
            granted = oauth.credentials.granted_scopes
            if granted is not None and not set(gmail.SCOPES).issubset(granted):
                raise ValueError("Required Gmail access not granted")
            profile = gmail.Gmail(credentials=oauth.credentials).profile()
            email = profile["emailAddress"].lower()
            encrypted = gmail.encrypt(oauth.credentials)
            with transaction.atomic():
                lock_admin_organization(request.user)
                mailbox = GmailMailbox.objects.select_for_update().filter(email__iexact=email).first()
                if mailbox and mailbox.organization_id != request.user.organization_id:
                    raise ValueError("Mailbox already connected")
                if mailbox:
                    mailbox.encrypted_credentials = encrypted
                    mailbox.is_active = True
                    mailbox.sync_error = ""
                    mailbox.save()
                else:
                    GmailMailbox.objects.create(organization_id=request.user.organization_id, email=email,
                        encrypted_credentials=encrypted, connected_at=timezone.now(), connected_by=request.user,
                        history_id=profile["historyId"])
        except Exception:
            # Provider errors can contain credentials; never echo or log their text.
            return redirect("/dashboard/?gmail=failed#tickets")
        return redirect("/dashboard/?gmail=connected#tickets")


class MailboxDisconnect(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]

    def post(self, request, pk):
        with transaction.atomic():
            lock_admin_organization(request.user)
            mailbox = get_object_or_404(GmailMailbox, pk=pk, organization_id=request.user.organization_id)
            mailbox.is_active = False
            mailbox.encrypted_credentials = ""
            mailbox.save(update_fields=["is_active", "encrypted_credentials"])
        return Response(status=204)
