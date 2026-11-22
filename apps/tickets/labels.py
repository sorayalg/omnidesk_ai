import re
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from apps.accounts.views import SessionAccountView
from apps.accounts.permissions import HasActiveOrganization
from .access import lock_member
from .models import EngineeringLabel, EngineeringTicket
from .engineering_workflow import touch


def data(label):
    return {"id": label.pk, "name": label.name, "color": label.color}


def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {"name", "color"}: raise ValidationError("Name and color are required.")
    name, color = payload["name"], payload["color"]
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40: raise ValidationError("Use a label name of 1 to 40 characters.")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color): raise ValidationError("Use a hex color such as #0f766e.")
    return name.strip(), color.lower()


class LabelList(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def get(self, request):
        return Response({"results": [data(label) for label in EngineeringLabel.objects.filter(organization_id=request.user.organization_id)]})

    def post(self, request):
        name, color = validate(request.data)
        with transaction.atomic():
            actor = lock_member(request.user)
            labels = EngineeringLabel.objects.filter(organization_id=actor.organization_id)
            if labels.filter(name__iexact=name).exists(): raise ValidationError("This label name already exists.")
            if labels.count() >= 100: raise ValidationError("Maximum 100 labels per company.")
            label = EngineeringLabel.objects.create(organization_id=actor.organization_id, name=name, color=color, created_by=actor)
        return Response(data(label), status=201)


class LabelDetail(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def patch(self, request, pk):
        name, color = validate(request.data)
        with transaction.atomic():
            actor = lock_member(request.user)
            label = get_object_or_404(EngineeringLabel.objects.select_for_update(), pk=pk, organization_id=actor.organization_id)
            if EngineeringLabel.objects.filter(organization_id=actor.organization_id, name__iexact=name).exclude(pk=pk).exists(): raise ValidationError("This label name already exists.")
            old = data(label)
            label.name, label.color = name, color
            label.save()
            if old["name"] != name or old["color"] != color:
                for ticket in EngineeringTicket.objects.select_for_update().filter(labels=label, support_ticket__organization_id=actor.organization_id):
                    touch(ticket, actor, "label_edited", {"label": {"from": old["name"], "to": name}, "label_color": {"from": old["color"], "to": color}})
        return Response(data(label))


class TicketLabel(SessionAccountView):
    permission_classes = [HasActiveOrganization]

    def post(self, request, pk):
        if not isinstance(request.data, dict) or set(request.data) != {"label_id", "selected"} or type(request.data["label_id"]) is not int or type(request.data["selected"]) is not bool: raise ValidationError("Invalid label selection.")
        with transaction.atomic():
            actor = lock_member(request.user)
            ticket = get_object_or_404(EngineeringTicket.objects.select_for_update(), pk=pk, support_ticket__organization_id=actor.organization_id)
            label = get_object_or_404(EngineeringLabel, pk=request.data["label_id"], organization_id=actor.organization_id)
            selected = request.data["selected"]
            current = ticket.labels.filter(pk=label.pk).exists()
            if selected != current:
                if selected: ticket.labels.add(label)
                else: ticket.labels.remove(label)
                touch(ticket, actor, "label_added" if selected else "label_removed", {"label": {"from": None if selected else label.name, "to": label.name if selected else None}})
        return Response({"labels": [data(item) for item in ticket.labels.all()]})
