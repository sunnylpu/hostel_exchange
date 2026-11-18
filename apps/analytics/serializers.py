from rest_framework import serializers
from apps.analytics.models import AuditEntry

class AuditEntrySerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True)
    actor_role = serializers.CharField(source="actor.role", read_only=True)

    class Meta:
        model = AuditEntry
        fields = [
            "id", "institution_id", "actor", "actor_username", "actor_role",
            "action", "target_model", "target_id", "changes_payload",
            "client_ip", "recorded_at"
        ]
        read_only_fields = fields
