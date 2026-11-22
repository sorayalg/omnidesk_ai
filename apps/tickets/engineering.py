from zoneinfo import ZoneInfo
from django.db import transaction
from django.db.models import Count, Q, OuterRef, Subquery, Value
from django.db.models.functions import Concat
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.accounts.views import SessionAccountView
from apps.accounts.permissions import HasActiveOrganization
from .access import lock_member
from .models import Ticket, EngineeringTicket, EngineeringNotification, EngineeringUpdate, EngineeringReadReceipt, EngineeringActivity
from .analytics import organization_members
from .screenshots import screenshot_data
from .engineering_workflow import STATUSES, PRIORITIES, annotate_reads, ordered, filter_rows, touch, mark_read


def data(row, user=None, detail=True):
    def person(user):
        return {"id": user.pk, "name": user.get_full_name().strip() or user.email} if user else None
    return {"id": row.pk, "support_ticket_id": row.support_ticket_id,
        "subject": row.support_ticket.subject, "description": row.description,
        "customer": {"name": row.support_ticket.customer_name, "company": row.support_ticket.customer_company, "email": row.support_ticket.customer_email},
        "linked_urls": row.linked_urls, "labels": [{"id": label.pk, "name": label.name, "color": label.color} for label in row.labels.all()],
        "screenshots": [screenshot_data(image) for image in row.support_ticket.screenshots.select_related("uploaded_by").defer("content").all()] if detail else [],
        "status": row.status, "priority": row.priority, "due_date": row.due_date, "queue_position": row.queue_position, "revision": row.revision,
        "is_unread": bool(user and row.revision > getattr(row, "seen_revision", 0)),
        "is_overdue": bool(row.due_date and row.status != "resolved" and row.due_date < timezone.localdate(timezone=ZoneInfo(row.support_ticket.organization.timezone))),
        "read_by": [{"id": receipt.user_id, "name": receipt.user.get_full_name().strip() or receipt.user.email, "read_at": receipt.read_at, "current": receipt.revision >= row.revision} for receipt in row.read_receipts.all() if receipt.revision > 0],
        "last_moved_by": {"name":(getattr(row,"last_move_name","") or "").strip() or getattr(row,"last_move_email",None),"at":getattr(row,"last_move_at",None)} if getattr(row,"last_move_at",None) else None,
        "last_assigned_by": {"name":(getattr(row,"last_assign_name","") or "").strip() or getattr(row,"last_assign_email",None),"at":getattr(row,"last_assign_at",None)} if getattr(row,"last_assign_at",None) else None,
        "result": row.result, "description_doc": row.description_doc, "result_doc": row.result_doc, "created_by": person(row.created_by),
        "assigned_to": person(row.assigned_to), "resolved_by": person(row.resolved_by),
        "created_at": row.created_at, "updated_at": row.updated_at, "resolved_at": row.resolved_at,
        "updates": [{"id": update.pk, "body": update.body, "author": person(update.author), "created_at": update.created_at} for update in row.updates.select_related("author").all()] if detail else [],
        "activity": [{"id": event.pk, "kind": event.kind, "actor": person(event.actor), "changes": event.changes, "at": event.created_at} for event in row.activity.select_related("actor").all()[:30]] if detail else []}


def rows(user):
    query = EngineeringTicket.objects.filter(support_ticket__organization_id=user.organization_id).select_related(
        "support_ticket__organization", "created_by", "assigned_to", "resolved_by").prefetch_related("read_receipts__user", "labels")
    moves = EngineeringActivity.objects.filter(ticket_id=OuterRef("pk"), changes__has_key="status").order_by("-pk").annotate(who=Concat("actor__first_name",Value(" "),"actor__last_name"))
    assignments = EngineeringActivity.objects.filter(ticket_id=OuterRef("pk"), changes__has_key="assigned_to").order_by("-pk").annotate(who=Concat("actor__first_name",Value(" "),"actor__last_name"))
    query = query.annotate(last_move_name=Subquery(moves.values("who")[:1]),last_move_email=Subquery(moves.values("actor__email")[:1]),last_move_at=Subquery(moves.values("created_at")[:1]),
        last_assign_name=Subquery(assignments.values("who")[:1]),last_assign_email=Subquery(assignments.values("actor__email")[:1]),last_assign_at=Subquery(assignments.values("created_at")[:1]))
    return annotate_reads(query, user)


class EngineeringList(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        selected = request.query_params.get("status", "pending")
        if selected not in (*STATUSES, "all"):
            raise ValidationError("Invalid status.")
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            raise ValidationError("Invalid page.")
        query = filter_rows(rows(request.user), request)
        counts = {key: 0 for key in STATUSES}
        counts.update({item["status"]: item["total"] for item in query.values("status").annotate(total=Count("pk"))})
        counts["all"] = sum(counts.values())
        if selected != "all":
            query = query.filter(status=selected)
        engineers = organization_members(request.user.organization_id).filter(is_active=True, email_verified_at__isnull=False)
        return Response({"counts": counts, "count": query.count(), "results": [data(row, request.user, detail=False) for row in ordered(query)[(page-1)*25:page*25]],
            "engineers": [{"id": user.pk, "name": user.get_full_name().strip() or user.email} for user in engineers]})

    def post(self, request):
        if not isinstance(request.data, dict) or not {"support_ticket_id", "description"}.issubset(request.data) or set(request.data) - {"support_ticket_id", "description", "description_doc", "customer_name", "customer_company", "linked_urls"}:
            raise ValidationError("Support ticket and description are required.")
        description = request.data["description"]
        pk = request.data["support_ticket_id"]
        if not isinstance(pk, int) or isinstance(pk, bool) or not isinstance(description, str) or not 1 <= len(description.strip()) <= 20000:
            raise ValidationError("Provide a valid ticket and description (1?20000 characters).")
        with transaction.atomic():
            actor = lock_member(request.user)
            if actor.role == "engineer":
                raise PermissionDenied("Support staff create referrals.")
            ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk, organization_id=actor.organization_id)
            if ticket.status == "non_support":
                raise ValidationError("Return this ticket to support first.")
            existing = rows(actor).filter(support_ticket=ticket).first()
            if existing:
                return Response(data(existing, actor))
            from .rich_text import clean_document
            from django.core.validators import URLValidator
            from django.core.exceptions import ValidationError as DjangoValidationError
            doc = {}
            if "description_doc" in request.data:
                doc, description = clean_document(request.data["description_doc"])
                if not description: raise ValidationError("Describe the issue before sending.")
            urls = request.data.get("linked_urls", [])
            if not isinstance(urls, list) or len(urls) > 10: raise ValidationError("Maximum 10 URLs.")
            validator = URLValidator(schemes=["http", "https"])
            for url in urls:
                if not isinstance(url, str) or len(url) > 2000: raise ValidationError("Invalid URL.")
                try: validator(url)
                except DjangoValidationError: raise ValidationError("Use a valid http or https URL.")
            for field in ("customer_name", "customer_company"):
                value = request.data.get(field, getattr(ticket, field))
                if not isinstance(value, str) or len(value) > 200: raise ValidationError("Customer details must be at most 200 characters.")
                setattr(ticket, field, value.strip())
            ticket.save(update_fields=["customer_name", "customer_company"])
            row = EngineeringTicket.objects.create(support_ticket=ticket, description=description.strip(), description_doc=doc, linked_urls=urls, created_by=actor)
            mark_read(row, actor, row.revision)
            return Response(data(rows(actor).get(pk=row.pk), actor), status=201)


class EngineeringDetail(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request, pk):
        return Response(data(get_object_or_404(rows(request.user), pk=pk), request.user))

    def patch(self, request, pk):
        if not isinstance(request.data, dict) or not request.data or set(request.data) - {"assigned_to", "status", "result", "description_doc", "result_doc", "expected_updated_at", "priority", "due_date", "queue_position"}:
            raise ValidationError("Invalid update.")
        with transaction.atomic():
            actor = lock_member(request.user)
            row = get_object_or_404(EngineeringTicket.objects.select_for_update(), pk=pk, support_ticket__organization_id=actor.organization_id)
            if "expected_updated_at" in request.data:
                from django.utils.dateparse import parse_datetime
                expected = request.data["expected_updated_at"]
                if not isinstance(expected, str): raise ValidationError("Invalid update timestamp.")
                try: timestamp = parse_datetime(expected)
                except ValueError: timestamp = None
                if timestamp != row.updated_at:
                    return Response({"code": "engineering_conflict"}, status=409)
            previous = {"status": row.status, "assigned_to": row.assigned_to_id, "priority": row.priority,
                "due_date": row.due_date.isoformat() if row.due_date else None, "queue_position": row.queue_position}
            previous_owner_name = row.assigned_to.get_full_name().strip() or row.assigned_to.email if row.assigned_to_id else None
            manager = actor.role in ("admin", "manager")
            if not manager and row.assigned_to_id not in (None, actor.pk) and set(request.data) & {"priority", "due_date", "queue_position"}:
                raise PermissionDenied("Only the owner or a manager can prioritize this ticket.")
            if "assigned_to" in request.data:
                target = request.data["assigned_to"]
                if target is not None and (not isinstance(target, int) or isinstance(target, bool)):
                    raise ValidationError("Invalid engineer.")
                if not manager and target != actor.pk and not (target is None and row.assigned_to_id == actor.pk):
                    raise PermissionDenied("You can assign yourself; managers can assign other members.")
                row.assigned_to = get_object_or_404(organization_members(actor.organization_id), pk=target, is_active=True, email_verified_at__isnull=False) if target else None
            if not manager and (set(request.data) & {"result", "description_doc", "result_doc"}) and row.assigned_to_id != actor.pk:
                raise PermissionDenied("Claim the ticket before editing its documents.")
            if "result" in request.data:
                result = request.data["result"]
                if not isinstance(result, str) or len(result) > 20000:
                    raise ValidationError("Invalid result.")
                row.result = result.strip()
            from .rich_text import clean_document
            if "description_doc" in request.data:
                row.description_doc, row.description = clean_document(request.data["description_doc"])
                if not row.description: raise ValidationError("Description cannot be empty.")
            if "result_doc" in request.data:
                row.result_doc, row.result = clean_document(request.data["result_doc"])
            elif "result" in request.data:
                row.result_doc = {}
            target_status = request.data.get("status", row.status)
            if target_status not in STATUSES:
                raise ValidationError("Invalid status.")
            if target_status == "in_progress" and row.assigned_to_id is None:
                row.assigned_to = actor
            if "priority" in request.data:
                if request.data["priority"] not in PRIORITIES: raise ValidationError("Invalid priority.")
                row.priority = request.data["priority"]
            if "due_date" in request.data:
                from datetime import date
                value = request.data["due_date"]
                if value not in (None, "") and not isinstance(value, str): raise ValidationError("Use an ISO due date.")
                try: row.due_date = date.fromisoformat(value) if value else None
                except (ValueError, TypeError): raise ValidationError("Use an ISO due date.")
            if "queue_position" in request.data:
                value = request.data["queue_position"]
                if type(value) is not int or not 1 <= value <= 10000: raise ValidationError("Queue position must be 1 to 10000.")
                row.queue_position = value
            if row.status == "resolved" and target_status != "resolved":
                row.resolved_at = None
                row.resolved_by = None
                EngineeringNotification.objects.filter(engineering_ticket=row, kind="result", read_at__isnull=True).update(read_at=timezone.now())
            completed = row.status != "resolved" and target_status == "resolved"
            if target_status == "resolved" and not row.result:
                raise ValidationError("Record the investigation result first.")
            if completed:
                row.resolved_at = timezone.now()
                row.resolved_by = actor
            row.status = target_status
            row.save()
            current = {"status": row.status, "assigned_to": row.assigned_to_id, "priority": row.priority,
                "due_date": row.due_date.isoformat() if row.due_date else None, "queue_position": row.queue_position}
            changes = {key: {"from": previous[key], "to": current[key]} for key in previous if previous[key] != current[key]}
            if "assigned_to" in changes:
                changes["assigned_to"]["from_name"] = previous_owner_name
                changes["assigned_to"]["to_name"] = (row.assigned_to.get_full_name().strip() or row.assigned_to.email) if row.assigned_to_id else None
            touch(row, actor, "updated", changes)
            if completed:
                recipients = {row.created_by_id, row.support_ticket.assigned_to_id} - {None}
                EngineeringNotification.objects.bulk_create([EngineeringNotification(recipient_id=recipient, engineering_ticket=row) for recipient in recipients])
            return Response(data(rows(actor).get(pk=row.pk), actor))


class EngineeringNotifications(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        query = EngineeringNotification.objects.filter(recipient=request.user,
            engineering_ticket__support_ticket__organization_id=request.user.organization_id, read_at__isnull=True).select_related("engineering_ticket__support_ticket")
        return Response({"count": query.count(), "results": [{"id": row.pk, "engineering_ticket_id": row.engineering_ticket_id,
            "kind": row.kind, "comment_id": row.comment_id, "support_ticket_id": row.engineering_ticket.support_ticket_id, "subject": row.engineering_ticket.support_ticket.subject} for row in query.order_by("-created_at")[:25]]})

    def patch(self, request):
        if not isinstance(request.data, dict) or set(request.data) != {"id"} or not isinstance(request.data["id"], int):
            raise ValidationError("Notification id required.")
        row = get_object_or_404(EngineeringNotification, pk=request.data["id"], recipient=request.user,
            engineering_ticket__support_ticket__organization_id=request.user.organization_id)
        row.read_at = timezone.now()
        row.save(update_fields=["read_at"])
        return Response(status=204)


from rest_framework.throttling import UserRateThrottle


class EngineeringSummaryThrottle(UserRateThrottle):
    rate = "5/min"
    scope = "engineering_summary"


class EngineeringSummary(SessionAccountView):
    permission_classes = [HasActiveOrganization]
    throttle_classes = [EngineeringSummaryThrottle]

    def post(self, request, pk):
        from .ai_summary import summarize
        if request.data:
            raise ValidationError("No request fields are accepted.")
        if request.user.role == "engineer":
            raise PermissionDenied("Support staff create referrals.")
        ticket = get_object_or_404(Ticket, pk=pk, organization_id=request.user.organization_id)
        if ticket.status == "non_support":
            raise ValidationError("Return this ticket to support first.")
        import json
        from .ai_summary import INSTRUCTIONS
        keys = ["issue_description", "customer_impact", "steps_to_reproduce", "expected_actual", "environment_errors", "support_checks", "engineering_request", "missing_information"]
        instructions = INSTRUCTIONS + "\nFor this form return ONLY a JSON object, no markdown fences. Use exactly these keys: " + ", ".join(keys) + ". Each value must be a string containing only the content of that section, without headings. Use newlines for bullet items. Keep the section values in the customer's language. Do not rename the keys. Use 'Not provided' where evidence is missing."
        result = summarize(ticket, instructions=instructions, actor=request.user, purpose="engineering_handoff")
        try:
            parsed = json.loads(result["description"])
        except (ValueError, TypeError):
            parsed = {"issue_description": result["description"]}
        if not isinstance(parsed, dict) or any(not isinstance(parsed.get(key, ""), str) for key in keys):
            from .ai_summary import SummaryUnavailable
            raise SummaryUnavailable()
        sections = {key: parsed.get(key, "") for key in keys}
        return Response({**result, "sections": sections})


class EngineeringUpdateView(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        if not isinstance(request.data, dict) or set(request.data) != {"body"}:
            raise ValidationError("Update body required.")
        body = request.data["body"]
        if not isinstance(body, str) or not 1 <= len(body.strip()) <= 20000:
            raise ValidationError("Update must contain 1 to 20000 characters.")
        with transaction.atomic():
            actor = lock_member(request.user)
            if actor.role == "engineer":
                raise PermissionDenied("Support staff add customer information.")
            row = get_object_or_404(EngineeringTicket.objects.select_for_update(), pk=pk, support_ticket__organization_id=actor.organization_id)
            EngineeringUpdate.objects.create(engineering_ticket=row, author=actor, body=body.strip())
            if row.status == "resolved":
                row.status = "pending"
                # Preserve the earlier result and resolver as investigation history.
            row.save()
            touch(row, actor, "customer_information")
            return Response(data(rows(actor).get(pk=row.pk), actor), status=201)
