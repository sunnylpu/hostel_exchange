from rest_framework import serializers
from apps.exchanges.models import ExchangeRequest, ExchangeProposal, ProposalParticipant
from apps.inventory.models import Bed, Room

class BedBriefSerializer(serializers.ModelSerializer):
    hostel_name = serializers.CharField(source="room.block.hostel.name", read_only=True)
    hostel_code = serializers.CharField(source="room.block.hostel.code", read_only=True)
    block_name = serializers.CharField(source="room.block.name", read_only=True)
    room_number = serializers.CharField(source="room.room_number", read_only=True)
    room_category = serializers.CharField(source="room.category", read_only=True)

    class Meta:
        model = Bed
        fields = [
            "id", "bed_code", "hostel_name", "hostel_code", "block_name",
            "room_number", "room_category"
        ]

class ExchangeRequestSerializer(serializers.ModelSerializer):
    current_bed_detail = BedBriefSerializer(source="current_bed", read_only=True)
    student_username = serializers.CharField(source="student.username", read_only=True)
    student_registration_number = serializers.CharField(source="student.registration_number", read_only=True)

    class Meta:
        model = ExchangeRequest
        fields = [
            "id", "student", "student_username", "student_registration_number",
            "current_bed", "current_bed_detail", "target_hostel_ids",
            "target_room_types", "specific_target_room", "reason_category",
            "notes", "status", "created_at", "updated_at"
        ]
        read_only_fields = ["id", "student", "current_bed", "status", "created_at", "updated_at"]

class ExchangeRequestCreateSerializer(serializers.Serializer):
    target_hostel_ids = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    target_room_types = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    specific_target_room_id = serializers.CharField(required=False, allow_null=True)
    reason_category = serializers.CharField(default="PERSONAL")
    notes = serializers.CharField(required=False, allow_blank=True, default="")

class ProposalParticipantSerializer(serializers.ModelSerializer):
    student_username = serializers.CharField(source="student.username", read_only=True)
    from_bed_detail = BedBriefSerializer(source="from_bed", read_only=True)
    to_bed_detail = BedBriefSerializer(source="to_bed", read_only=True)

    class Meta:
        model = ProposalParticipant
        fields = [
            "id", "rotation_order", "student", "student_username",
            "from_bed", "from_bed_detail", "to_bed", "to_bed_detail",
            "decision", "decided_at"
        ]

class ExchangeProposalSerializer(serializers.ModelSerializer):
    participants = ProposalParticipantSerializer(many=True, read_only=True)

    class Meta:
        model = ExchangeProposal
        fields = [
            "id", "cycle_length", "status", "score", "expires_at",
            "created_at", "participants"
        ]
