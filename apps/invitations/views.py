from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from apps.accounts.permissions import HasActiveOrganization
from apps.accounts.views import SessionAccountView
from .models import Invitation
from .serializers import CreateInvitationSerializer, InvitationSerializer
from .services import cancel_invitation, create_invitation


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
