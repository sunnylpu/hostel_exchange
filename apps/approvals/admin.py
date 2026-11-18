from django.contrib import admin
from apps.approvals.models import ApprovalRecord

@admin.register(ApprovalRecord)
class ApprovalRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "proposal", "approver", "decision", "is_cross_hostel", "created_at", "institution_id")
    list_filter = ("decision", "is_cross_hostel", "institution_id")
    search_fields = ("approver__username", "remarks", "proposal__id")
    readonly_fields = ("proposal", "approver", "decision", "remarks", "is_cross_hostel", "created_at")
