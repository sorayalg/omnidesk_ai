from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from apps.accounts.permissions import HasActiveOrganization
from apps.accounts.views import SessionAccountView
from types import SimpleNamespace
from django.core.exceptions import PermissionDenied
from apps.accounts.models import CustomUser
from apps.organizations.models import Organization


def lock_member(actor):
    Organization.objects.select_for_update().get(pk=actor.organization_id)
    fresh = CustomUser.objects.select_for_update().get(pk=actor.pk)
    if fresh.organization_id != actor.organization_id or not HasActiveOrganization().has_permission(SimpleNamespace(user=fresh), None):
        raise PermissionDenied
    return fresh
from .models import CalendarEvent, CalendarInvitation


class EventSerializer(serializers.ModelSerializer):
    is_owner = serializers.SerializerMethodField()
    invitation_status = serializers.SerializerMethodField()
    invitations = serializers.SerializerMethodField()

    def get_is_owner(self, obj):
        return obj.owner_id == self.context["request"].user.pk

    def get_invitation_status(self, obj):
        invitation = obj.invitations.filter(invitee=self.context["request"].user).first()
        return invitation.status if invitation else None

    def get_invitations(self, obj):
        if obj.owner_id != self.context["request"].user.pk:
            return []
        return [{"id": i.invitee_id, "status": i.status} for i in obj.invitations.all()]

    def validate_meeting_url(self, value):
        if value and not value.lower().startswith("https://"):
            raise serializers.ValidationError("Use an HTTPS meeting link.")
        return value

    class Meta:
        model = CalendarEvent
        fields = ("id", "title", "description", "kind", "starts_at", "ends_at", "completed", "reminder_minutes", "meeting_url", "is_owner", "invitation_status", "invitations")
        read_only_fields = ("id",)

    def validate(self, attrs):
        start = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        end = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if start and end and end <= start:
            raise serializers.ValidationError("End must be after start.")
        return attrs


def owned(request):
    return CalendarEvent.objects.filter(owner=request.user, organization_id=request.user.organization_id)


class CalendarList(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        start = parse_datetime(request.query_params.get("start", ""))
        end = parse_datetime(request.query_params.get("end", ""))
        if not start or not end or not start.tzinfo or not end.tzinfo or end <= start or (end - start).days > 370:
            raise ValidationError("A valid date range of at most 370 days is required.")
        events = CalendarEvent.objects.filter(organization_id=request.user.organization_id).filter(Q(owner=request.user) | Q(invitations__invitee=request.user, invitations__status="accepted")).filter(starts_at__lt=end, ends_at__gt=start).distinct()[:1000]
        return Response({"results": EventSerializer(events, many=True, context={"request": request}).data})

    def post(self, request):
        serializer = EventSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            actor = lock_member(request.user)
            event = serializer.save(owner=actor, organization_id=actor.organization_id)
        return Response(EventSerializer(event, context={"request": request}).data, status=201)


class CalendarDetail(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def patch(self, request, pk):
        with transaction.atomic():
            lock_member(request.user)
            event = get_object_or_404(owned(request).select_for_update(), pk=pk)
            serializer = EventSerializer(event, data=request.data, partial=True, context={"request": request})
            serializer.is_valid(raise_exception=True)
            serializer.save()
            if event.kind != "meeting":
                event.invitations.all().delete()
        return Response(serializer.data)

    def delete(self, request, pk):
        with transaction.atomic():
            lock_member(request.user)
            event = get_object_or_404(owned(request).select_for_update(), pk=pk)
            event.delete()
        return Response(status=204)


class CalendarMembers(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        members = CustomUser.objects.filter(organization_id=request.user.organization_id, is_active=True, email_verified_at__isnull=False, is_staff=False, is_superuser=False).exclude(pk=request.user.pk).order_by("first_name", "email")
        return Response({"results": [{"id": user.pk, "name": (user.get_full_name().strip() or user.email)} for user in members]})


class CalendarInvite(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        ids = request.data.get("members")
        if not isinstance(ids, list) or len(ids) > 100 or any(type(i) is not int for i in ids) or len(ids) != len(set(ids)):
            raise ValidationError("Provide a list of member IDs.")
        with transaction.atomic():
            actor = lock_member(request.user)
            event = get_object_or_404(owned(request).select_for_update(), pk=pk, kind="meeting")
            members = list(CustomUser.objects.filter(pk__in=ids, organization_id=actor.organization_id, is_active=True, email_verified_at__isnull=False, is_staff=False, is_superuser=False).exclude(pk=actor.pk))
            if len(members) != len(ids):
                raise ValidationError("Select active members of your organization.")
            event.invitations.exclude(invitee_id__in=ids).delete()
            for member in members:
                CalendarInvitation.objects.get_or_create(event=event, invitee=member)
        return Response(EventSerializer(event, context={"request": request}).data)


class CalendarInvitations(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        invitations = CalendarInvitation.objects.filter(invitee=request.user, status="pending", event__organization_id=request.user.organization_id).select_related("event", "event__owner")
        return Response({"results": [{"id": i.pk, "event": EventSerializer(i.event, context={"request": request}).data, "organizer": i.event.owner.get_full_name().strip() or i.event.owner.email} for i in invitations]})


class CalendarInvitationResponse(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        status = request.data.get("status")
        if status not in ("accepted", "declined"):
            raise ValidationError("Choose accepted or declined.")
        with transaction.atomic():
            lock_member(request.user)
            invitation = get_object_or_404(CalendarInvitation.objects.select_for_update(), pk=pk, invitee=request.user, event__organization_id=request.user.organization_id, status="pending")
            invitation.status = status
            invitation.save(update_fields=["status"])
        return Response({"status": status})
