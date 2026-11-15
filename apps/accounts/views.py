import logging
from hashlib import sha256

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CustomUser
from .serializers import EmailVerificationSerializer, OrganizationSignupSerializer, ResendVerificationSerializer
from .services import confirm_email, register_organization, send_verification_email, verification_user
from .throttling import ResendVerificationThrottle, SignupThrottle, VerifyEmailThrottle

logger = logging.getLogger(__name__)


class PublicOnboardingView(APIView):
    # These endpoints do not use cookies, establish sessions, or grant login tokens.
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]


@method_decorator(sensitive_post_parameters("password1", "password2"), name="dispatch")
class OrganizationSignupView(PublicOnboardingView):
    throttle_classes = [SignupThrottle]

    def post(self, request):
        serializer = OrganizationSignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            register_organization(
                organization_name=data["organization_name"], first_name=data["first_name"],
                last_name=data["last_name"], email=data["email"], password=data["password1"],
            )
        except (ValidationError, IntegrityError):
            return Response({"detail": "Registration failed. Check your details and try again."},
                            status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            # Never log raw request data or bearer verification links.
            logger.error("Organization signup delivery failed.")
            return Response({"detail": "Email delivery unavailable. Please try again later."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"detail": "Account created. Check your email to verify your account."},
                        status=status.HTTP_201_CREATED)


class EmailVerificationView(PublicOnboardingView):
    throttle_classes = [VerifyEmailThrottle]

    def get(self, request):
        """Safe link preview for a future frontend; GET never activates accounts."""
        return self.verify(request.query_params, activate=False)

    def post(self, request):
        return self.verify(request.data, activate=True)

    def verify(self, data, *, activate):
        serializer = EmailVerificationSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        try:
            if activate:
                confirm_email(serializer.validated_data["token"])
            else:
                verification_user(serializer.validated_data["token"])
        except ValidationError:
            return Response({"detail": "Verification link is invalid, expired, or already used."},
                            status=status.HTTP_400_BAD_REQUEST)
        message = "Email verified. Account activated." if activate else "Token is valid. Submit it to confirm your email."
        response = Response({"detail": message})
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response


class ResendVerificationView(PublicOnboardingView):
    throttle_classes = [ResendVerificationThrottle]

    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = CustomUser.objects.normalize_email(serializer.validated_data["email"])
        user = CustomUser.objects.filter(
            email__iexact=email, account_type=CustomUser.AccountType.ORGANIZATION,
            role=CustomUser.Role.ADMIN, is_active=False, email_verified_at__isnull=True,
        ).first()
        key = "accounts:resend-email:" + sha256(email.encode()).hexdigest()
        if user and cache.add(key, True, 60):
            try:
                send_verification_email(user)
            except Exception:
                logger.error("Verification email redelivery failed.")
                cache.delete(key)
        return Response({"detail": "If the account is awaiting verification, an email will be sent."},
                        status=status.HTTP_202_ACCEPTED)
