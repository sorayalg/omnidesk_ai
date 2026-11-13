from django.contrib import admin

from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return request.user.is_superuser and request.user.is_active

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and request.user.is_active

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and request.user.is_active

    list_display = ("name", "is_active", "timezone", "created_at")
    list_filter = ("is_active", "timezone")
    search_fields = ("name",)
    readonly_fields = ("public_id", "created_at", "updated_at")

# Register your models here.
