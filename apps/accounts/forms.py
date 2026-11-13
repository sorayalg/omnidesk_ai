from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import CustomUser


class CustomUserCreationForm(UserCreationForm):
    """Internal admin form; never expose this as a public registration form."""
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            "email", "first_name", "last_name", "account_type", "organization", "role",
            "is_active", "is_staff", "is_superuser",
        )


class CustomUserChangeForm(UserChangeForm):
    """Internal admin form with access to privileged fields."""
    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = "__all__"
