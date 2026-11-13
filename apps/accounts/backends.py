from django.contrib.auth.backends import ModelBackend


class OrganizationModelBackend(ModelBackend):
    """Enforce account and organization state for login and session loading."""

    def user_can_authenticate(self, user):
        if not super().user_can_authenticate(user):
            return False
        if user.account_type == user.AccountType.INTERNAL:
            return user.organization_id is None and user.is_staff and not user.role
        return (
            user.account_type == user.AccountType.ORGANIZATION
            and user.organization_id is not None
            and not user.is_staff
            and not user.is_superuser
            and user.role in user.Role.values
            and user.email_verified_at is not None
            and user.organization.is_active
        )
