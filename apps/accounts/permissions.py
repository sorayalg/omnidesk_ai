from rest_framework.permissions import BasePermission


class HasActiveOrganization(BasePermission):
    """Workspace APIs require a verified account and an active organization.

    Account and billing endpoints must declare their own permissions explicitly.
    Subscription entitlement checks will be added with subscription management.
    """

    message = "An active organization is required to access this resource."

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
        )
