from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import CustomUserChangeForm, CustomUserCreationForm
from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    # User management includes password resets and privilege assignment.
    # Keep all of it restricted even when staff receive auth permissions.
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    form = CustomUserChangeForm
    add_form = CustomUserCreationForm
    list_display = ("email", "account_type", "organization", "role", "is_staff", "is_active")
    list_filter = ("account_type", "is_staff", "is_active", "role", "organization")
    list_select_related = ("organization",)
    search_fields = ("email", "first_name", "last_name", "organization__name")
    ordering = ("email",)
    readonly_fields = ("email_verified_at",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name")}),
        ("Account", {"fields": ("account_type", "organization", "role")}),
        ("Permissions", {"fields": (
            "is_active", "is_staff", "is_superuser", "groups", "user_permissions",
        )}),
        ("Important dates", {"fields": ("last_login", "date_joined", "email_verified_at")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": (
            "email", "first_name", "last_name", "account_type", "organization", "role", "is_active", "is_staff",
            "is_superuser", "password1", "password2",
        )}),
    )
