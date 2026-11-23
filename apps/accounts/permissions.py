from rest_framework.permissions import BasePermission
from apps.subscriptions.models import Subscription


class HasActiveOrganization(BasePermission):
    """Workspace APIs require a verified account, active organization and subscription.

    Account and billing endpoints must declare their own permissions explicitly.
    """

    message = "An active organization and a valid subscription are required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.account_type == user.AccountType.ORGANIZATION
            and not user.is_staff
            and not user.is_superuser
            and user.role in user.Role.values
            and user.email_verified_at is not None
            and user.organization_id is not None
            and user.organization.is_active
            and Subscription.objects.valid().filter(organization_id=user.organization_id).exists()
        )


class IsOrganizationAdmin(HasActiveOrganization):
    message = "Organization administrator access is required."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == request.user.Role.ADMIN
