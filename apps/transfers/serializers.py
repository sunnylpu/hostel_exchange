from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from apps.transfers.models import TransferRecord
from apps.exchanges.serializers import BedBriefSerializer

class TransferRecordSerializer(serializers.ModelSerializer):
    student_username = serializers.CharField(source="student.username", read_only=True)
    student_registration_number = serializers.CharField(source="student.registration_number", read_only=True)
    old_bed_detail = BedBriefSerializer(source="old_bed", read_only=True)
    new_bed_detail = BedBriefSerializer(source="new_bed", read_only=True)
    pdf_download_url = serializers.SerializerMethodField()

    class Meta:
        model = TransferRecord
        fields = [
            "id", "proposal", "student", "student_username", "student_registration_number",
            "old_bed", "old_bed_detail", "new_bed", "new_bed_detail",
            "transferred_at", "verification_hash", "pdf_letter_file", "pdf_download_url"
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_pdf_download_url(self, obj):
        request = self.context.get("request")
        if obj.pdf_letter_file:
            if request:
                return request.build_absolute_uri(f"/api/v1/transfers/records/{obj.id}/pdf/")
            return f"/api/v1/transfers/records/{obj.id}/pdf/"
        return None
