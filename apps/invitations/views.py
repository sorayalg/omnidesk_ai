from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from apps.accounts.permissions import HasActiveOrganization
from apps.accounts.views import PublicOnboardingView, SessionAccountView
from .models import Invitation
from .serializers import AcceptInvitationSerializer, CreateInvitationSerializer, InvitationSerializer
from .services import accept_invitation, cancel_invitation, create_invitation
from .services import InvitationDeliveryError, invitation_for_token


class AcceptInvitationThrottle(AnonRateThrottle):
    scope = "invitation_accept"
    rate = "10/min"


@method_decorator(sensitive_post_parameters("password", "token"), name="dispatch")
class InvitationAcceptView(PublicOnboardingView):
    throttle_classes = [AcceptInvitationThrottle]

    def get(self, request):
        # Email scanners may follow the link; GET must never consume a token.
        try:
            invitation = invitation_for_token(request.query_params.get("token"))
        except DjangoValidationError:
            raise ValidationError({"detail": "Invalid or expired invitation."}) from None
        response = Response({
            "organization": invitation.organization.name,
            "expires_at": invitation.expires_at,
            "detail": "Submit your token, first_name, last_name and password to accept the invitation.",
        })
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response

    def post(self, request):
        serializer = AcceptInvitationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            accept_invitation(**serializer.validated_data)
        except DjangoValidationError:
            raise ValidationError({"detail": "Unable to accept invitation. Check the token and account details, including password requirements."}) from None
        response = Response({"detail": "Account created. You can now log in."}, status=status.HTTP_201_CREATED)
        response["Cache-Control"] = "no-store"
        return response


class IsOrganizationAdmin(HasActiveOrganization):
    message = "Organization administrator access is required."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == request.user.Role.ADMIN


class InvitationPagination(PageNumberPagination):
    page_size = 50


class InvitationListCreateView(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]

    def get(self, request):
        invitations = Invitation.objects.filter(
            organization_id=request.user.organization_id,
        ).order_by("-created_at", "-pk")
        paginator = InvitationPagination()
        page = paginator.paginate_queryset(invitations, request, view=self)
        return paginator.get_paginated_response(InvitationSerializer(page, many=True).data)

    def post(self, request):
        serializer = CreateInvitationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            invitation, token = create_invitation(actor=request.user, **serializer.validated_data)
        except InvitationDeliveryError:
            return Response({"detail": "Invitation email delivery unavailable. Please try again later."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict if hasattr(error, "message_dict") else error.messages) from None
        # The bearer token is returned once, only to the creating administrator.
        return Response({**InvitationSerializer(invitation).data, "token": token}, status=status.HTTP_201_CREATED)


class InvitationCancelView(SessionAccountView):
    permission_classes = [IsOrganizationAdmin]

    def post(self, request, invitation_id):
        try:
            invitation = cancel_invitation(actor=request.user, invitation_id=invitation_id)
        except DjangoValidationError as error:
            raise ValidationError(error.messages) from None
        return Response(InvitationSerializer(invitation).data)
