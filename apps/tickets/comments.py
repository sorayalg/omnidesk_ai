import base64
from uuid import UUID
from django.db import transaction
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.accounts.views import SessionAccountView
from apps.accounts.permissions import HasActiveOrganization
from .access import lock_member
from .analytics import organization_members
from .models import EngineeringTicket, EngineeringComment, EngineeringCommentImage, EngineeringNotification
from .screenshots import valid_image, TYPES, LIMIT
from .engineering_workflow import touch


def person(user):
    return {"id": user.pk, "name": user.get_full_name().strip() or user.email}


def data(row, user):
    return {"id": row.pk, "body": row.body, "author": person(row.author), "version": row.version,
        "created_at": row.created_at, "edited_at": row.edited_at, "can_edit": row.author_id == user.pk,
        "mentions": [person(member) for member in row.mentions.all()],
        "images": [{"id": image.pk, "filename": image.filename, "url": f"/api/tickets/engineering/comment-images/{image.pk}/"} for image in row.images.all()]}


def validate_payload(payload, actor):
    if not isinstance(payload, dict) or set(payload) - {"body", "mentions", "images", "keep_images", "request_id", "expected_version"}:
        raise ValidationError("Invalid comment.")
    body = payload.get("body", "")
    if not isinstance(body, str) or len(body) > 20000: raise ValidationError("Maximum 20000 characters.")
    ids = payload.get("mentions", [])
    if not isinstance(ids, list) or len(ids) > 20 or any(type(pk) is not int for pk in ids): raise ValidationError("Invalid mentions.")
    members = list(organization_members(actor.organization_id).filter(pk__in=ids, is_active=True, email_verified_at__isnull=False))
    if len(members) != len(set(ids)): raise ValidationError("Mention active members of this company only.")
    uploads = payload.get("images", [])
    if not isinstance(uploads, list) or len(uploads) > 5: raise ValidationError("Maximum 5 images.")
    images = []
    for image in uploads:
        if not isinstance(image, dict): raise ValidationError("Invalid image.")
        name, mime, encoded = image.get("filename"), image.get("mime_type"), image.get("data")
        if not isinstance(name, str) or not isinstance(mime, str) or mime not in TYPES or not isinstance(encoded, str) or len(encoded) > 7*1024*1024: raise ValidationError("Invalid image.")
        try: content = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError): raise ValidationError("Invalid image.")
        valid_image(content, mime)
        images.append({"filename": name[:200], "mime_type": mime, "content": content})
    if sum(len(image["content"]) for image in images) > LIMIT: raise ValidationError("Images must total at most 5 MB per request.")
    return body.strip(), members, images


def notifications(comment, members, previous):
    ids = {member.pk for member in members} - {comment.author_id}
    EngineeringNotification.objects.filter(comment=comment, kind="mention", read_at__isnull=True).exclude(recipient_id__in=ids).delete()
    EngineeringNotification.objects.bulk_create([EngineeringNotification(recipient_id=pk, engineering_ticket=comment.engineering_ticket,
        kind="mention", comment=comment) for pk in ids - previous])


class CommentList(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request, pk):
        ticket = get_object_or_404(EngineeringTicket, pk=pk, support_ticket__organization_id=request.user.organization_id)
        query = ticket.comments.select_related("author").prefetch_related("mentions", Prefetch("images", queryset=EngineeringCommentImage.objects.defer("content")))
        before = request.query_params.get("before")
        if before:
            try: query = query.filter(pk__lt=int(before))
            except ValueError: raise ValidationError("Invalid cursor.")
        rows = list(query.order_by("-pk")[:26])
        members = organization_members(request.user.organization_id).filter(is_active=True, email_verified_at__isnull=False).order_by("first_name", "email")
        return Response({"results": [data(row, request.user) for row in reversed(rows[:25])], "older_before": rows[24].pk if len(rows)>25 else None,
            "members": [person(member) for member in members]})

    def post(self, request, pk):
        with transaction.atomic():
            actor = lock_member(request.user)
            ticket = get_object_or_404(EngineeringTicket, pk=pk, support_ticket__organization_id=actor.organization_id)
            body, members, images = validate_payload(request.data, actor)
            if not body and not images: raise ValidationError("Write a comment or add an image.")
            try: request_id = UUID(str(request.data["request_id"]))
            except (KeyError, ValueError, TypeError): raise ValidationError("Request id required.")
            existing = EngineeringComment.objects.filter(request_id=request_id).first()
            if existing:
                if existing.author_id != actor.pk or existing.engineering_ticket_id != pk: raise PermissionDenied()
                if existing.body != body or set(existing.mentions.values_list("pk", flat=True)) != {member.pk for member in members}:
                    return Response({"code": "comment_conflict"}, status=409)
                return Response(data(existing, actor))
            comment = EngineeringComment.objects.create(engineering_ticket=ticket, author=actor, body=body, request_id=request_id)
            comment.mentions.set(members)
            EngineeringCommentImage.objects.bulk_create([EngineeringCommentImage(comment=comment, **image) for image in images])
            touch(ticket, actor, "comment_added", {"comment_id": comment.pk})
            notifications(comment, members, set())
            return Response(data(comment, actor), status=201)


class CommentDetail(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def patch(self, request, pk):
        if not isinstance(request.data, dict): raise ValidationError("Invalid comment.")
        with transaction.atomic():
            actor = lock_member(request.user)
            comment = get_object_or_404(EngineeringComment.objects.select_for_update(), pk=pk, engineering_ticket__support_ticket__organization_id=actor.organization_id)
            if comment.author_id != actor.pk: raise PermissionDenied("You can edit your own comments only.")
            if type(request.data.get("expected_version")) is not int or request.data["expected_version"] != comment.version:
                return Response({"code": "comment_conflict"}, status=409)
            body, members, images = validate_payload(request.data, actor)
            keep = request.data.get("keep_images", list(comment.images.values_list("pk", flat=True)))
            if not isinstance(keep, list) or any(type(pk) is not int for pk in keep) or not set(keep).issubset(set(comment.images.values_list("pk", flat=True))): raise ValidationError("Invalid images.")
            if len(keep)+len(images)>5 or (not body and not keep and not images): raise ValidationError("Write a comment or add up to 5 images.")
            previous = set(comment.mentions.values_list("pk", flat=True))
            comment.body, comment.edited_at = body, timezone.now()
            comment.version += 1
            comment.save()
            comment.mentions.set(members)
            comment.images.exclude(pk__in=keep).delete()
            EngineeringCommentImage.objects.bulk_create([EngineeringCommentImage(comment=comment, **image) for image in images])
            touch(comment.engineering_ticket, actor, "comment_edited", {"comment_id": comment.pk})
            notifications(comment, members, previous)
            return Response(data(comment, actor))


class CommentImage(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request, pk):
        row = get_object_or_404(EngineeringCommentImage, pk=pk, comment__engineering_ticket__support_ticket__organization_id=request.user.organization_id)
        response = HttpResponse(bytes(row.content), content_type=row.mime_type)
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response
