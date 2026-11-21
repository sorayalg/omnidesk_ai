from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.accounts.views import SessionAccountView
from apps.accounts.permissions import HasActiveOrganization
from .access import lock_member
from .models import Ticket, EngineeringTicket, EngineeringNotification, EngineeringUpdate
from .analytics import organization_members
from .screenshots import screenshot_data


def data(row):
    def person(user):
        return {"id": user.pk, "name": user.get_full_name().strip() or user.email} if user else None
    return {"id": row.pk, "support_ticket_id": row.support_ticket_id,
        "subject": row.support_ticket.subject, "description": row.description,
        "customer": {"name": row.support_ticket.customer_name, "company": row.support_ticket.customer_company, "email": row.support_ticket.customer_email},
        "linked_urls": row.linked_urls,
        "screenshots": [screenshot_data(image) for image in row.support_ticket.screenshots.select_related("uploaded_by").all()],
        "status": row.status, "result": row.result, "description_doc": row.description_doc, "result_doc": row.result_doc, "created_by": person(row.created_by),
        "assigned_to": person(row.assigned_to), "resolved_by": person(row.resolved_by),
        "created_at": row.created_at, "updated_at": row.updated_at, "resolved_at": row.resolved_at,
        "updates": [{"id": update.pk, "body": update.body, "author": person(update.author), "created_at": update.created_at} for update in row.updates.select_related("author").all()]}


def rows(user):
    return EngineeringTicket.objects.filter(support_ticket__organization_id=user.organization_id).select_related(
        "support_ticket", "created_by", "assigned_to", "resolved_by")


class EngineeringList(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        selected = request.query_params.get("status", "pending")
        if selected not in ("pending", "in_progress", "resolved", "all"):
            raise ValidationError("Invalid status.")
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            raise ValidationError("Invalid page.")
        query = rows(request.user)
        search = request.query_params.get("q", "").strip()[:200]
        if search:
            query = query.filter(Q(support_ticket__subject__icontains=search) | Q(description__icontains=search))
        if request.query_params.get("mine") == "1":
            query = query.filter(assigned_to=request.user)
        counts = {"pending": 0, "in_progress": 0, "resolved": 0}
        counts.update({item["status"]: item["total"] for item in query.values("status").annotate(total=Count("pk"))})
        counts["all"] = sum(counts.values())
        if selected != "all":
            query = query.filter(status=selected)
        engineers = organization_members(request.user.organization_id).filter(role="engineer", is_active=True, email_verified_at__isnull=False)
        return Response({"counts": counts, "count": query.count(), "results": [data(row) for row in query[(page-1)*25:page*25]],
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
                return Response(data(existing))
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
            return Response(data(rows(actor).get(pk=row.pk)), status=201)


class EngineeringDetail(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request, pk):
        return Response(data(get_object_or_404(rows(request.user), pk=pk)))

    def patch(self, request, pk):
        if not isinstance(request.data, dict) or not request.data or set(request.data) - {"assigned_to", "status", "result", "description_doc", "result_doc"}:
            raise ValidationError("Invalid update.")
        with transaction.atomic():
            actor = lock_member(request.user)
            row = get_object_or_404(EngineeringTicket.objects.select_for_update(), pk=pk, support_ticket__organization_id=actor.organization_id)
            if actor.role not in ("engineer", "admin", "manager"):
                raise PermissionDenied("Engineering staff update this ticket.")
            if row.status == "resolved":
                raise ValidationError("This investigation is complete. Add new information to reopen it.")
            if "assigned_to" in request.data:
                target = request.data["assigned_to"]
                if target is not None and (not isinstance(target, int) or isinstance(target, bool)):
                    raise ValidationError("Invalid engineer.")
                if actor.role == "engineer" and (target not in (None, actor.pk) or row.assigned_to_id not in (None, actor.pk)):
                    raise PermissionDenied("Only claim unassigned work or release your own work.")
                row.assigned_to = get_object_or_404(organization_members(actor.organization_id), pk=target, role="engineer", is_active=True, email_verified_at__isnull=False) if target else None
            if actor.role == "engineer" and (set(request.data) & {"status", "result", "description_doc", "result_doc"}) and row.assigned_to_id != actor.pk:
                raise PermissionDenied("Claim the ticket before updating it.")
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
            if target_status not in ("pending", "in_progress", "resolved"):
                raise ValidationError("Invalid status.")
            if row.status == "resolved" and target_status != "resolved":
                raise ValidationError("Create a new referral to request another investigation.")
            completed = row.status != "resolved" and target_status == "resolved"
            if target_status == "resolved" and not row.result:
                raise ValidationError("Record the investigation result first.")
            if completed:
                row.resolved_at = timezone.now()
                row.resolved_by = actor
            row.status = target_status
            row.save()
            if completed:
                recipients = {row.created_by_id, row.support_ticket.assigned_to_id} - {None}
                EngineeringNotification.objects.bulk_create([EngineeringNotification(recipient_id=recipient, engineering_ticket=row) for recipient in recipients])
            return Response(data(rows(actor).get(pk=row.pk)))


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
        result = summarize(ticket, instructions=instructions)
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
            return Response(data(rows(actor).get(pk=row.pk)), status=201)
