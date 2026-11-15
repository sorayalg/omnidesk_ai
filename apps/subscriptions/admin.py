from django.contrib import admin
from django.utils import timezone

from .models import Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("organization", "status", "starts_at", "ends_at", "is_currently_valid")
    list_filter = ("status",)
    list_select_related = ("organization",)
    search_fields = ("organization__name", "organization__public_id")
    readonly_fields = ("created_at", "updated_at")
    fields = ("organization", "status", "starts_at", "ends_at", "created_at", "updated_at")
    actions = None

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        # Cancel instead of deleting so the record and admin history remain available.
        return False

    def get_readonly_fields(self, request, obj=None):
        # An entitlement must not be reassigned to a different organization.
        return self.readonly_fields + (("organization",) if obj else ())

    @admin.display(boolean=True, description="Valid now")
    def is_currently_valid(self, obj):
        now = timezone.now()
        return obj.status == Subscription.Status.ACTIVE and obj.starts_at <= now < obj.ends_at
