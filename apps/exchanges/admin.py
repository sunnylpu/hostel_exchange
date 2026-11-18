from django.contrib import admin
from apps.exchanges.models import ExchangeRequest, ExchangeProposal, ProposalParticipant

@admin.register(ExchangeRequest)
class ExchangeRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "current_bed", "status", "reason_category", "created_at", "institution_id")
    list_filter = ("status", "reason_category", "institution_id")
    search_fields = ("student__username", "student__registration_number", "current_bed__bed_code")
    readonly_fields = ("created_at", "updated_at")

class ProposalParticipantInline(admin.TabularInline):
    model = ProposalParticipant
    extra = 0
    readonly_fields = ("student", "from_bed", "to_bed", "rotation_order", "decision", "decided_at")

@admin.register(ExchangeProposal)
class ExchangeProposalAdmin(admin.ModelAdmin):
    list_display = ("id", "cycle_length", "status", "score", "expires_at", "created_at", "institution_id")
    list_filter = ("status", "cycle_length", "institution_id")
    search_fields = ("id",)
    inlines = [ProposalParticipantInline]
    readonly_fields = ("created_at",)

@admin.register(ProposalParticipant)
class ProposalParticipantAdmin(admin.ModelAdmin):
    list_display = ("proposal", "rotation_order", "student", "from_bed", "to_bed", "decision", "decided_at")
    list_filter = ("decision", "rotation_order")
    search_fields = ("student__username", "from_bed__bed_code", "to_bed__bed_code")
