from django.db import transaction
from django.db.models import Count, Q, F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from apps.accounts.views import SessionAccountView
from apps.accounts.permissions import HasActiveOrganization
from .models import EngineeringTicket, EngineeringReadReceipt, SupportReadReceipt, Ticket
from .engineering import rows, data
from .engineering_workflow import STATUSES, filter_rows, ordered, mark_read
from .analytics import organization_members
from .access import lock_member


class EngineeringRead(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        if not isinstance(request.data, dict) or set(request.data) - {"revision", "read"}: raise ValidationError("Invalid receipt.")
        if "read" in request.data and type(request.data["read"]) is not bool: raise ValidationError("Invalid read state.")
        with transaction.atomic():
            actor = lock_member(request.user)
            ticket = get_object_or_404(EngineeringTicket.objects.select_for_update(), pk=pk, support_ticket__organization_id=actor.organization_id)
            if request.data.get("read") is False:
                EngineeringReadReceipt.objects.filter(ticket=ticket, user=actor).delete()
            else:
                revision = request.data.get("revision")
                if type(revision) is not int or not 1 <= revision <= ticket.revision: raise ValidationError("Invalid revision.")
                mark_read(ticket, actor, revision)
        return Response(data(rows(request.user).get(pk=pk), request.user, detail=False))


class SupportRead(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        if not isinstance(request.data, dict) or set(request.data) - {"message_id", "read"}: raise ValidationError("Invalid receipt.")
        if "read" in request.data and type(request.data["read"]) is not bool: raise ValidationError("Invalid read state.")
        with transaction.atomic():
            actor = lock_member(request.user)
            ticket = get_object_or_404(Ticket, pk=pk, organization_id=actor.organization_id)
            if request.data.get("read") is False:
                SupportReadReceipt.objects.filter(ticket=ticket, user=actor).delete()
                return Response({"read": False})
            message_id = request.data.get("message_id")
            if type(message_id) is not int or not ticket.messages.filter(pk=message_id).exists(): raise ValidationError("Invalid message.")
            receipt, _ = SupportReadReceipt.objects.get_or_create(ticket=ticket, user=actor)
            if message_id >= receipt.message_id:
                receipt.message_id = message_id
                receipt.read_at = timezone.now()
                receipt.save()
        return Response({"read": True, "message_id": receipt.message_id})


class EngineeringBoard(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        query = filter_rows(rows(request.user), request)
        column_filter = request.query_params.get("column")
        if column_filter and column_filter not in STATUSES: raise ValidationError("Invalid column.")
        try:
            page = int(request.query_params.get("page", 1))
            if not 1 <= page <= 1000000: raise ValueError()
        except ValueError: raise ValidationError("Invalid page.")
        columns = []
        for status in ([column_filter] if column_filter else STATUSES):
            column = query.filter(status=status)
            count = column.count()
            columns.append({"status": status, "count": count, "page": page, "has_more": count > page * 25,
                "results": [data(row, request.user, detail=False) for row in ordered(column)[(page-1)*25:page*25]]})
        return Response({"columns": columns})


class EngineeringWorkload(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        engineers = organization_members(request.user.organization_id).filter(Q(role="engineer") | Q(pk__in=EngineeringTicket.objects.filter(support_ticket__organization_id=request.user.organization_id).values("assigned_to_id")), is_active=True).order_by("first_name", "email")
        query = rows(request.user)
        summary = {row["assigned_to_id"]:row for row in query.values("assigned_to_id").annotate(
            pending=Count("pk", filter=Q(status="pending")), queued=Count("pk", filter=Q(status="queued")),
            in_progress=Count("pk", filter=Q(status="in_progress")), resolved=Count("pk", filter=Q(status="resolved")))}
        results = []
        for member in engineers:
            counts = summary.get(member.pk, {})
            working = query.filter(assigned_to=member, status="in_progress")
            results.append({"id":member.pk, "name":member.get_full_name().strip() or member.email,
                **{key:counts.get(key,0) for key in STATUSES},
                "working_on":[data(row,request.user,detail=False) for row in ordered(working)[:10]]})
        return Response({"results":results, "unassigned":query.filter(assigned_to__isnull=True).exclude(status="resolved").count()})
