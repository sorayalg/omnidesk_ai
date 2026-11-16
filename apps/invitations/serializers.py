from rest_framework import serializers

from apps.accounts.models import CustomUser
from apps.accounts.serializers import StrictSerializer
from .models import Invitation


class CreateInvitationSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=CustomUser.Role.choices)


class AcceptInvitationSerializer(StrictSerializer):
    token = serializers.CharField(max_length=256, write_only=True)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class InvitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "status", "created_at", "expires_at", "is_pending"]
        read_only_fields = fields
