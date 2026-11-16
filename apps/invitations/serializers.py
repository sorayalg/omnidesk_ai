from rest_framework import serializers

from apps.accounts.models import CustomUser
from apps.accounts.serializers import StrictSerializer
from .models import Invitation


class CreateInvitationSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=CustomUser.Role.choices)


class InvitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "status", "created_at", "expires_at", "is_pending"]
        read_only_fields = fields
