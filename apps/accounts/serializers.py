from collections.abc import Mapping

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import CustomUser


class StrictSerializer(serializers.Serializer):
    """Unknown fields are errors, especially client-supplied privileges."""

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            unknown = set(data) - set(self.fields)
            if unknown:
                raise serializers.ValidationError({key: ["This field is not allowed."] for key in unknown})
        return super().to_internal_value(data)


class OrganizationSignupSerializer(StrictSerializer):
    organization_name = serializers.CharField(max_length=255)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password1 = serializers.CharField(write_only=True, trim_whitespace=False)
    password2 = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_email(self, value):
        email = CustomUser.objects.normalize_email(value)
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("This email is already registered.")
        return email

    def validate(self, data):
        if data["password1"] != data["password2"]:
            raise serializers.ValidationError({"password2": ["Passwords do not match."]})
        user = CustomUser(email=data["email"], first_name=data["first_name"], last_name=data["last_name"])
        try:
            validate_password(data["password1"], user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password1": error.messages}) from None
        return data


class EmailVerificationSerializer(StrictSerializer):
    token = serializers.CharField(max_length=2048)


class ResendVerificationSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)


class LoginSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=1024)


class OrganizationMemberSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    presence = serializers.SerializerMethodField()
    devices = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = ["id", "first_name", "last_name", "email", "role", "status", "last_login", "presence", "devices"]
        read_only_fields = fields

    def get_status(self, user):
        if user.email_verified_at is None:
            return "unverified"
        return "active" if user.is_active else "inactive"

    def get_presence(self, user):
        return self.context["presence"].get(user.pk, {}).get("presence", "unknown")

    def get_devices(self, user):
        return self.context["presence"].get(user.pk, {}).get("devices", [])


class UpdateMemberSerializer(StrictSerializer):
    role = serializers.ChoiceField(choices=CustomUser.Role.choices, required=False)
    is_active = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide a role or account activation change.")
        return attrs
