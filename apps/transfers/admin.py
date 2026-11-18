from django.contrib import admin
from apps.transfers.models import TransferRecord

@admin.register(TransferRecord)
class TransferRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "old_bed", "new_bed", "transferred_at", "verification_hash", "institution_id")
    list_filter = ("institution_id", "transferred_at")
    search_fields = ("student__username", "student__registration_number", "verification_hash")
    readonly_fields = ("proposal", "student", "old_bed", "new_bed", "transferred_at", "verification_hash", "pdf_letter_file")
