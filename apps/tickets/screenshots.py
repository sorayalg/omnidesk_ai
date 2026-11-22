import base64
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.response import Response
from apps.accounts.views import SessionAccountView
from apps.accounts.permissions import HasActiveOrganization
from .models import Ticket, TicketScreenshot
from .gmail import Gmail
from .access import lock_member

TYPES = {"image/png", "image/jpeg", "image/webp"}
LIMIT = 5 * 1024 * 1024


def valid_image(content, mime):
    if not content or len(content) > LIMIT:
        raise ValidationError("Images must be at most 5 MB.")
    valid = (mime == "image/png" and content.startswith(b"\x89PNG\r\n\x1a\n")) or (mime == "image/jpeg" and content.startswith(b"\xff\xd8\xff")) or (mime == "image/webp" and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    if not valid: raise ValidationError("Use a PNG, JPEG or WebP image.")


def screenshot_data(row):
    return {"id": row.pk, "filename": row.filename, "source": "support" if row.uploaded_by_id else "customer",
        "url": f"/api/tickets/screenshots/{row.pk}/", "uploaded_by": row.uploaded_by.get_full_name().strip() or row.uploaded_by.email if row.uploaded_by_id else None}


def index_images(ticket, message, payload):
    def walk(part):
        mime = part.get("mimeType")
        body = part.get("body", {})
        remote = body.get("attachmentId", "")
        if mime in TYPES and body.get("size", 0) <= LIMIT:
            inline = body.get("data", "")
            if remote or inline:
                content = b""
                if inline:
                    try:
                        content = base64.urlsafe_b64decode(inline + "=" * (-len(inline) % 4))
                        valid_image(content, mime)
                    except (ValueError, ValidationError):
                        return
                key = remote or f"inline:{part.get('partId', '0')}"
                TicketScreenshot.objects.get_or_create(ticket=ticket, message=message, remote_attachment_id=key,
                    defaults={"filename": (part.get("filename") or "Customer screenshot")[:200], "mime_type": mime, "content": content})
        for child in part.get("parts", []): walk(child)
    walk(payload)


class ScreenshotList(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk, organization_id=request.user.organization_id)
        return Response({"results": [screenshot_data(row) for row in ticket.screenshots.select_related("uploaded_by").defer("content").order_by("created_at")]})

    def post(self, request, pk):
        if request.user.role == "engineer": raise PermissionDenied()
        ticket = get_object_or_404(Ticket.objects.select_related("mailbox"), pk=pk, organization_id=request.user.organization_id)
        if request.data == {"import_customer": True}:
            failed = False
            if ticket.mailbox.is_active:
                for message in ticket.messages.filter(is_outbound=False, has_attachments=True).exclude(gmail_message_id=None):
                    try:
                        raw = Gmail(ticket.mailbox).call(f"messages/{message.gmail_message_id}", params={"format": "full"})
                        index_images(ticket, message, raw.get("payload", {}))
                    except Exception:
                        failed = True
            return Response({"results": [screenshot_data(row) for row in ticket.screenshots.select_related("uploaded_by").defer("content").order_by("created_at")], "import_failed": failed})
        if not isinstance(request.data, dict) or set(request.data) != {"filename", "mime_type", "data"}: raise ValidationError("Invalid image.")
        mime = request.data["mime_type"]
        name = request.data["filename"]
        encoded = request.data["data"]
        if not isinstance(mime, str) or mime not in TYPES or not isinstance(name, str) or not isinstance(encoded, str) or len(encoded) > 7 * 1024 * 1024: raise ValidationError("Invalid image.")
        try: content = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError): raise ValidationError("Invalid image.")
        valid_image(content, mime)
        with transaction.atomic():
            actor = lock_member(request.user)
            if ticket.screenshots.filter(uploaded_by__isnull=False).count() >= 10: raise ValidationError("Maximum 10 support screenshots per ticket.")
            row = TicketScreenshot.objects.create(ticket=ticket, uploaded_by=actor, filename=name[:200], mime_type=mime, content=content)
        return Response(screenshot_data(row), status=201)


class ScreenshotContent(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request, pk):
        row = get_object_or_404(TicketScreenshot.objects.select_related("ticket__mailbox", "message"), pk=pk, ticket__organization_id=request.user.organization_id)
        content = bytes(row.content)
        if not content:
            try:
                remote = Gmail(row.ticket.mailbox).call(f"messages/{row.message.gmail_message_id}/attachments/{row.remote_attachment_id}")
                encoded = remote["data"]
                content = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
                valid_image(content, row.mime_type)
            except Exception: return Response({"code": "screenshot_unavailable"}, status=503)
        response = HttpResponse(content, content_type=row.mime_type)
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response
