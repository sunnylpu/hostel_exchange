from django.contrib import admin
from apps.policy.models import PolicyRule

@admin.register(PolicyRule)
class PolicyRuleAdmin(admin.ModelAdmin):
    list_display = (
        "name", "institution_id", "cooling_off_days", "proposal_ttl_hours",
        "max_chain_length", "allow_cross_gender", "is_active"
    )
    list_filter = ("is_active", "institution_id")
    search_fields = ("name", "institution_id")
