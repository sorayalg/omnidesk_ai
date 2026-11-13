from django.contrib import admin

from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "timezone", "created_at")
    list_filter = ("is_active", "timezone")
    search_fields = ("name",)
    readonly_fields = ("public_id", "created_at", "updated_at")

# Register your models here.
