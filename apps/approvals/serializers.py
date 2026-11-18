from rest_framework import serializers
from apps.approvals.models import ApprovalRecord
from apps.exchanges.serializers import ExchangeProposalSerializer

class ApprovalRecordSerializer(serializers.ModelSerializer):
    approver_username = serializers.CharField(source="approver.username", read_only=True)
    approver_role = serializers.CharField(source="approver.role", read_only=True)

    class Meta:
        model = ApprovalRecord
        fields = [
            "id", "proposal", "approver", "approver_username", "approver_role",
            "decision", "remarks", "is_cross_hostel", "created_at"
        ]
        read_only_fields = ["id", "proposal", "approver", "created_at"]

class WardenApprovalActionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["APPROVE", "REJECT"])
    remarks = serializers.CharField(min_length=5, help_text="Mandatory written remarks justifying decision")
