from django.contrib import admin
from apps.analytics.models import AuditEntry

@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    list_display = ("id", "recorded_at", "actor", "action", "target_model", "target_id", "institution_id")
    list_filter = ("action", "target_model", "institution_id", "recorded_at")
    search_fields = ("actor__username", "target_id", "action")
    readonly_fields = [f.name for f in AuditEntry._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
