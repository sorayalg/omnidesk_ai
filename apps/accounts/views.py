import logging
from hashlib import sha256

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CustomUser
from .member_services import MemberChangeError, update_member, remove_member
from .devices import device_type
from .permissions import HasActiveOrganization, IsOrganizationAdmin
from .presence import end_session, heartbeat, member_presence
from .serializers import OrganizationMemberSerializer
from .serializers import UpdateMemberSerializer
from .serializers import LoginSerializer, StrictSerializer
from .throttling import LoginThrottle
from apps.subscriptions.models import Subscription
from .serializers import EmailVerificationSerializer, OrganizationSignupSerializer, ResendVerificationSerializer
from .services import confirm_email, register_organization, send_verification_email, verification_user
from .throttling import ResendVerificationThrottle, SignupThrottle, VerifyEmailThrottle

logger = logging.getLogger(__name__)


class SessionAccountView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    renderer_classes = [JSONRenderer]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class CsrfTokenView(SessionAccountView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrf_token": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(sensitive_post_parameters("password"), name="dispatch")
class LoginView(SessionAccountView):
    # Explicit CSRF protection is required even before a session exists.
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(request=request, **serializer.validated_data)
        if user is None or user.account_type != CustomUser.AccountType.ORGANIZATION:
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_400_BAD_REQUEST)
        login(request, user)
        return Response({"detail": "Logged in.", "csrf_token": get_token(request)})


class LogoutView(SessionAccountView):
    def post(self, request):
        user, session_key = request.user, request.session.session_key
        logout(request)
        end_session(user, session_key)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PresenceHeartbeatView(SessionAccountView):
    permission_classes = [HasActiveOrganization]
    http_method_names = ["post", "options"]

    def post(self, request):
        # Identity is exclusively session-owned; reject impersonation fields.
        serializer = StrictSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = device_type(request.headers.get("User-Agent", ""))
        if not heartbeat(request.user, request.session.session_key, device):
            return Response({"detail": "Presence temporarily unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CurrentAccountView(SessionAccountView):
    def get(self, request):
        user = request.user
        organization = user.organization
        subscription = Subscription.objects.filter(organization_id=user.organization_id).first()
        valid = Subscription.objects.valid().filter(organization_id=user.organization_id).exists()
        return Response({
            "id": user.pk, "email": user.email,
            "first_name": user.first_name, "last_name": user.last_name, "role": user.role,
            "organization": {
                "id": str(organization.public_id), "name": organization.name,
                "is_active": organization.is_active,
            } if organization else None,
            "subscription": {
                "status": subscription.status, "starts_at": subscription.starts_at,
                "ends_at": subscription.ends_at, "is_valid": valid,
            } if subscription else None,
            "can_access_workspace": bool(organization and organization.is_active and valid),
        })


class OrganizationMemberPagination(PageNumberPagination):
    page_size = 50


class OrganizationMemberListView(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        # The organization always comes from the authenticated session.
        members = CustomUser.objects.filter(
            organization_id=request.user.organization_id,
            account_type=CustomUser.AccountType.ORGANIZATION, removed_at__isnull=True,
        ).only(
            "id", "first_name", "last_name", "email", "role", "is_active",
            "email_verified_at", "last_login", "session_version",
        ).order_by("last_name", "first_name", "pk")
        paginator = OrganizationMemberPagination()
        page = paginator.paginate_queryset(members, request, view=self)
        presence = member_presence(request.user.organization_id, page)
        return paginator.get_paginated_response(OrganizationMemberSerializer(page, many=True, context={"presence": presence}).data)


class OrganizationMemberUpdateView(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]
    http_method_names = ["patch", "delete", "options"]

    def delete(self, request, member_id):
        try:
            remove_member(actor=request.user, member_id=member_id)
        except MemberChangeError as error:
            code = 404 if error.code == "member_not_found" else 409
            return Response({"code": error.code, "detail": error.detail}, status=code)
        return Response(status=204)

    def patch(self, request, member_id):
        serializer = UpdateMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            member = update_member(actor=request.user, member_id=member_id, **serializer.validated_data)
        except MemberChangeError as error:
            code = 409 if error.code == "last_admin" else 404 if error.code == "member_not_found" else 400
            return Response({"code": error.code, "detail": error.detail}, status=code)
        if member.pk == request.user.pk and not member.is_active:
            logout(request)
        presence = member_presence(member.organization_id, [member])
        return Response(OrganizationMemberSerializer(member, context={"presence": presence}).data)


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
