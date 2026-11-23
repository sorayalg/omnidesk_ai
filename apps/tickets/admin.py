from django.contrib import admin
from .models import AIQuota, AIUsageDay, AIRequestLog


@admin.register(AIQuota)
class AIQuotaAdmin(admin.ModelAdmin):
    list_display = ["organization", "daily_limit"]
    search_fields = ["organization__name"]


@admin.register(AIUsageDay)
class AIUsageAdmin(admin.ModelAdmin):
    list_display = ["organization", "day", "requests"]
    readonly_fields = ["organization", "day", "requests"]
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(AIRequestLog)
class AIRequestAdmin(admin.ModelAdmin):
    list_display = ["id", "usage_day", "purpose", "provider", "model", "status", "input_tokens", "output_tokens", "created_at"]
    readonly_fields = [field.name for field in AIRequestLog._meta.fields]
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False
