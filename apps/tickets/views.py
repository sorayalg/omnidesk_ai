import re
import secrets
import time
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, OuterRef, Subquery, Prefetch, Q, Value, IntegerField, BooleanField, Case, When, F
from django.db.models.functions import Substr, Coalesce
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from rest_framework.exceptions import ValidationError as APIValidationError
from rest_framework.response import Response

from apps.accounts.permissions import HasActiveOrganization, IsOrganizationAdmin
from apps.accounts.views import SessionAccountView
from apps.accounts.organization_access import lock_admin_organization
from . import gmail
from .models import GmailMailbox, Ticket, TicketMessage, TicketResolution, EngineeringTicket, SupportReadReceipt
from .services import reply
from .access import lock_member
from .assignment import AssignmentConflict, assign_ticket, eligible_members
from .analytics import analytics_data, organization_members, page_number, period
from .activity import member_activity
from .report_periods import report_events
from .company_analytics import company_analytics
from .sync_health import mailbox_health
from .engineering import data as engineering_data
from .workflow import with_workflow, WAITING
from django.db.models.functions import ExtractIsoWeekDay


def member_data(member):
    if member is None:
        return None
    return {"id": member.pk, "name": member.get_full_name().strip() or member.email,
            "email": member.email, "is_active": member.is_active and member.email_verified_at is not None}


def ticket_queryset(user=None):
    last = TicketMessage.objects.filter(ticket_id=OuterRef("pk"), is_outbound=True,
        delivery="sent").order_by("-occurred_at", "-pk")
    query = with_workflow(Ticket.objects.all())
    if user:
        receipts = SupportReadReceipt.objects.filter(ticket_id=OuterRef("pk"), user=user)
        query = query.annotate(latest_message_id=Subquery(TicketMessage.objects.filter(ticket_id=OuterRef("pk")).order_by("-pk").values("pk")[:1]),
            last_read_message_id=Coalesce(Subquery(receipts.values("message_id")[:1]), Value(0), output_field=IntegerField())).annotate(
            is_unread=Case(When(latest_message_id__gt=F("last_read_message_id"),then=Value(True)),default=Value(False),output_field=BooleanField()))
    return query.select_related("mailbox", "assigned_to", "non_support_by").prefetch_related(Prefetch("engineering_tickets", queryset=EngineeringTicket.objects.select_related("support_ticket__organization", "created_by", "assigned_to", "resolved_by").prefetch_related("read_receipts__user", "labels"))).annotate(
        preview=Substr(Subquery(TicketMessage.objects.filter(ticket_id=OuterRef("pk")).order_by("-occurred_at", "-pk").values("body")[:1]), 1, 160),
        last_reply_at=Subquery(last.values("occurred_at")[:1]),
        last_reply_agent_id=Subquery(last.values("agent_id")[:1]),
        last_reply_first_name=Subquery(last.values("agent__first_name")[:1]),
        last_reply_last_name=Subquery(last.values("agent__last_name")[:1]),
        last_reply_email=Subquery(last.values("agent__email")[:1]))


def ticket_data(ticket):
    engineering = list(ticket.engineering_tickets.all())
    waiting = ticket.waiting_status
    return {"id": ticket.pk, "subject": ticket.subject, "customer_email": ticket.customer_email,
        "customer_company": ticket.customer_company, "customer_name": ticket.customer_name, "status": ticket.status, "waiting_status": waiting, "mailbox": ticket.mailbox.email,
        "preview": ticket.preview or "", "is_unread": getattr(ticket,"is_unread",False), "latest_message_id": getattr(ticket,"latest_message_id",None),
        "last_message_at": ticket.last_message_at, "first_replied_at": ticket.first_replied_at,
        "mailbox_active": ticket.mailbox.is_active, "gmail_thread_id": ticket.gmail_thread_id,
        "assigned_to": member_data(ticket.assigned_to), "assigned_at": ticket.assigned_at,
        "engineering_tickets": [engineering_data(row, detail=False) for row in engineering],
        "assignment_version": ticket.assignment_version,
        "non_support_by": member_data(ticket.non_support_by), "non_support_at": ticket.non_support_at,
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
        return get_object_or_404(ticket_queryset(request.user), pk=pk,
                                 organization_id=request.user.organization_id)


class TicketList(TicketView):
    def get(self, request):
        tickets = with_workflow(Ticket.objects.filter(organization_id=request.user.organization_id))
        tab_counts = tickets.aggregate(
            all=Count("pk", filter=~Q(status__in=["non_support", "resolved"]), distinct=True),
            awaiting=Count("pk", filter=Q(waiting_status="awaiting_support_reply"), distinct=True),
            awaiting_customer_reply=Count("pk", filter=Q(waiting_status="awaiting_customer_reply"), distinct=True),
            awaiting_engineering_reply=Count("pk", filter=Q(waiting_status="awaiting_engineering_reply"), distinct=True),
            mine=Count("pk", filter=Q(assigned_to=request.user) & ~Q(status__in=["non_support", "resolved"]), distinct=True),
            engineering=Count("pk", filter=Q(engineering_tickets__isnull=False) & ~Q(status__in=["non_support", "resolved"]), distinct=True),
            engineering_resolved=Count("pk", filter=Q(engineering_tickets__status="resolved") & ~Q(status__in=["non_support", "resolved"]), distinct=True),
            resolved=Count("pk", filter=Q(status="resolved"), distinct=True),
            non_support=Count("pk", filter=Q(status="non_support"), distinct=True))
        ownership = request.query_params.get("ownership", "all")
        if ownership == "mine":
            tickets = tickets.filter(assigned_to=request.user)
        elif ownership == "engineering":
            tickets = tickets.filter(engineering_tickets__isnull=False).distinct()
        elif ownership == "engineering_resolved":
            tickets = tickets.filter(engineering_tickets__status="resolved").exclude(status__in=["resolved", "non_support"]).distinct()
        elif ownership == "unassigned":
            tickets = tickets.filter(assigned_to__isnull=True)
        elif ownership != "all":
            raise APIValidationError("Invalid ownership filter.")
        search = request.query_params.get("q", "").strip()[:200]
        if search:
            match = re.fullmatch(r"(?:ticket\s*)?#?(\d+)", search, re.IGNORECASE)
            if match:
                number = int(match.group(1))
                tickets = tickets.filter(pk=number) if number <= 9223372036854775807 else tickets.none()
            else:
                tickets = tickets.filter(Q(subject__icontains=search) | Q(customer_name__icontains=search) |
                    Q(customer_company__icontains=search) | Q(customer_email__icontains=search) |
                    Q(messages__body__icontains=search)).distinct()
        unread = ticket_queryset(request.user).filter(organization_id=request.user.organization_id, is_unread=True)
        unread_count = unread.exclude(status__in=["resolved", "non_support"]).count()
        if request.query_params.get("unread") == "1": tickets = tickets.filter(pk__in=unread.values("pk"))
        counts = {key: 0 for key in Ticket.Status.values}
        counts.update({row["status"]: row["total"] for row in tickets.values("status").annotate(total=Count("pk", distinct=True))})
        status = request.query_params.get("status", "pending")
        if status not in ["all", *Ticket.Status.values, *WAITING]:
            raise APIValidationError("Invalid status.")
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            raise APIValidationError("Invalid page.")
        filtered = tickets.exclude(status__in=["non_support", "resolved"]) if status == "all" else tickets.filter(waiting_status=status) if status in WAITING else tickets.filter(status=status)
        rows = ticket_queryset(request.user).filter(pk__in=filtered.values("pk")).order_by("-last_message_at", "-pk")
        offset = (page - 1) * 25
        return Response({"unread_count": unread_count, "tab_counts": tab_counts, "counts": counts, "count": filtered.count(), "page": page,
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
        if not isinstance(request.data, dict) or set(request.data) != {"status"} or request.data["status"] not in ("pending", "resolved", "non_support"):
            raise APIValidationError("Choose pending, resolved or non-support.")
        with transaction.atomic():
            actor = lock_member(request.user)
            if actor.role == "engineer":
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied("Support staff manage customer ticket status.")
            ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk,
                organization_id=actor.organization_id)
            target = request.data["status"]
            if ticket.status != target:
                ticket.status = target
                ticket.resolved_at = timezone.now() if target == "resolved" else None
                if target == "non_support":
                    ticket.non_support_by = actor
                    ticket.non_support_at = timezone.now()
                else:
                    ticket.non_support_by = None
                    ticket.non_support_at = None
                ticket.save(update_fields=["status", "resolved_at", "non_support_by", "non_support_at"])
                if target == "resolved":
                    TicketResolution.objects.create(ticket=ticket, resolved_by=actor, resolved_at=ticket.resolved_at)
        return Response(status=204)


class TicketAnalytics(TicketView):
    def get(self, request):
        return Response(analytics_data(request))


class CompanyAnalytics(TicketView):
    def get(self, request):
        return Response(company_analytics(request))


class MemberTicketAnalytics(TicketView):
    def get(self, request, member_id):
        member = get_object_or_404(organization_members(request.user.organization_id), pk=member_id)
        _, _, after, before = period(request)
        kind = request.query_params.get("kind", "assigned")
        rows = ticket_queryset().filter(organization_id=request.user.organization_id)
        if kind == "assigned":
            rows = rows.filter(assigned_to=member).exclude(status__in=["resolved", "non_support"])
        elif kind == "resolved":
            ids = TicketResolution.objects.filter(ticket__organization_id=request.user.organization_id,
                resolved_by=member, resolved_at__gte=after, resolved_at__lt=before).values("ticket_id")
            rows = rows.filter(pk__in=ids)
        else:
            raise APIValidationError("Invalid ticket category.")
        page = page_number(request)
        return Response({"member": member_data(member), "kind": kind, "page": page, "count": rows.count(),
            "results": [ticket_data(ticket) for ticket in rows.order_by("-last_message_at", "-pk")[(page - 1) * 25:page * 25]]})


class MemberActivity(TicketView):
    def get(self, request, member_id):
        member = get_object_or_404(organization_members(request.user.organization_id), pk=member_id)
        data = member_activity(request, member)
        _, _, _, zone, assignments, resolutions = report_events(request)
        kind = request.query_params.get('kind', 'assigned_week')
        rows = ticket_queryset().filter(organization_id=request.user.organization_id)
        if kind in ('assigned_week', 'weekend_assignments'):
            events = assignments.filter(assigned_to=member)
            if kind == 'weekend_assignments':
                events = events.annotate(day=ExtractIsoWeekDay('assigned_at', tzinfo=zone)).filter(day__in=[6, 7])
            rows = rows.filter(pk__in=events.values('ticket_id'))
        elif kind == 'resolved_week':
            rows = rows.filter(pk__in=resolutions.filter(resolved_by=member).values('ticket_id'))
        elif kind == 'pending':
            rows = rows.filter(assigned_to=member, waiting_status='awaiting_support_reply')
        elif kind == 'assigned_open':
            rows = rows.filter(assigned_to=member).exclude(status__in=['resolved', 'non_support'])
        else:
            raise APIValidationError('Invalid activity category.')
        page = page_number(request)
        data['tickets'] = {'kind': kind, 'page': page, 'count': rows.count(), 'results': [ticket_data(ticket)
            for ticket in rows.order_by('-last_message_at', '-pk')[(page - 1) * 25:page * 25]]}
        return Response(data)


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
        rows = GmailMailbox.objects.filter(organization_id=request.user.organization_id).annotate(import_issue_count=Count("import_issues"))
        return Response({"configured": gmail.configured(), "results": [
            {"id": m.pk, "email": m.email, "is_active": m.is_active,
             "last_synced_at": m.last_synced_at, "sync_error": m.sync_error,
             "health": mailbox_health(m), "last_attempt_at": m.last_attempt_at,
             "next_retry_at": m.next_retry_at, "import_issue_count": m.import_issue_count} for m in rows]})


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
                    mailbox.connection_version += 1
                    mailbox.consecutive_failures = 0
                    mailbox.next_retry_at = None
                    mailbox.last_reconciled_at = None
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
            mailbox.connection_version += 1
            mailbox.save(update_fields=["is_active", "encrypted_credentials", "connection_version"])
        return Response(status=204)


from rest_framework.throttling import SimpleRateThrottle


class InboxRefreshThrottle(SimpleRateThrottle):
    scope = "inbox_refresh"
    rate = "2/min"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.organization_id}


class InboxRefresh(TicketView):
    throttle_classes = [InboxRefreshThrottle]

    def post(self, request):
        from .sync_health import run_sync
        if request.data:
            raise APIValidationError("No request fields are accepted.")
        mailboxes = list(GmailMailbox.objects.filter(organization_id=request.user.organization_id, is_active=True))
        results = []
        for mailbox in mailboxes:
            result = run_sync(mailbox.pk, force=True)
            mailbox.refresh_from_db()
            results.append({"id": mailbox.pk, "health": mailbox_health(mailbox), "success": result == "ok"})
        return Response({"results": results, "has_errors": any(not item["success"] for item in results)})
