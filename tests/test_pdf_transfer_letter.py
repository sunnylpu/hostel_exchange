import os
import pytest
from datetime import timedelta
from django.utils import timezone
from django.test import Client
from django.urls import reverse
from apps.accounts.models import User, UserRole, StudentProfile
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.policy.models import PolicyRule
from apps.exchanges.models import (
    ExchangeRequest,
    ExchangeRequestStatus,
    ExchangeProposal,
    ProposalStatus,
    ProposalParticipant,
    ParticipantDecision
)
from apps.transfers.models import TransferRecord
from apps.transfers.pdf import TransferLetterPDFGenerator
from apps.transfers.services.atomic_swap_service import AtomicSwapExecutor

@pytest.mark.django_db
class TestPDFTransferLetter:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.institution = "LPU_MAIN"
        self.hostel = Hostel.objects.create(institution_id=self.institution, name="Boys Hostel 1", code="BH-1", gender_segregation=GenderCategory.MALE)
        self.block = Block.objects.create(institution_id=self.institution, hostel=self.hostel, name="Block A", code="A")
        self.room1 = Room.objects.create(institution_id=self.institution, block=self.block, room_number="101", category=RoomCategory.STANDARD_SINGLE)
        self.room2 = Room.objects.create(institution_id=self.institution, block=self.block, room_number="102", category=RoomCategory.AC_SINGLE)
        self.bed1 = Bed.objects.create(institution_id=self.institution, room=self.room1, bed_code="A")
        self.bed2 = Bed.objects.create(institution_id=self.institution, room=self.room2, bed_code="A")

        self.student1 = User.objects.create_user(username="pdf_stu1", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311401")
        self.student2 = User.objects.create_user(username="pdf_stu2", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311402")

        BedOccupancy.objects.create(institution_id=self.institution, bed=self.bed1, student=self.student1, is_active=True)
        BedOccupancy.objects.create(institution_id=self.institution, bed=self.bed2, student=self.student2, is_active=True)

        self.req1 = ExchangeRequest.objects.create(institution_id=self.institution, student=self.student1, current_bed=self.bed1, status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL)
        self.req2 = ExchangeRequest.objects.create(institution_id=self.institution, student=self.student2, current_bed=self.bed2, status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL)

        self.proposal = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.APPROVED,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        ProposalParticipant.objects.create(institution_id=self.institution, proposal=self.proposal, request=self.req1, student=self.student1, from_bed=self.bed1, to_bed=self.bed2, rotation_order=1, decision=ParticipantDecision.ACCEPT)
        ProposalParticipant.objects.create(institution_id=self.institution, proposal=self.proposal, request=self.req2, student=self.student2, from_bed=self.bed2, to_bed=self.bed1, rotation_order=2, decision=ParticipantDecision.ACCEPT)

    def test_pdf_generation_content_and_sha256_hash(self):
        """FR-06: Generates vector PDF transfer certificate with valid SHA-256 digital hash."""
        prop, records = AtomicSwapExecutor.execute_swap(
            proposal_id=str(self.proposal.id),
            auto_dispatch_pdf=False
        )
        record = records[0]

        file_path = TransferLetterPDFGenerator.generate_pdf_for_record(str(record.id))
        record.refresh_from_db()

        assert record.pdf_letter_file is not None
        assert os.path.exists(record.pdf_letter_file.path)
        assert len(record.verification_hash) == 64  # SHA-256 hex string

        with open(record.pdf_letter_file.path, "rb") as f:
            header = f.read(5)
            assert header == b"%PDF-"

    def test_rest_api_transfer_endpoints(self):
        client = Client()
        client.force_login(self.student1)

        # 1. Execute swap via POST /api/v1/transfers/execute/<id>/
        exec_url = reverse("transfer_execute_swap", kwargs={"pk": self.proposal.id})
        exec_resp = client.post(exec_url)
        assert exec_resp.status_code == 200
        assert exec_resp.json()["proposal"]["status"] == ProposalStatus.EXECUTED
        records_data = exec_resp.json()["transfer_records"]
        assert len(records_data) == 2
        record_id = records_data[0]["id"]

        # 2. Query student transfer records via GET /api/v1/transfers/records/me/
        list_url = reverse("transfer_records_me")
        list_resp = client.get(list_url)
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 1
        assert list_resp.json()[0]["id"] == record_id

        # 3. Stream PDF certificate via GET /api/v1/transfers/records/<id>/pdf/
        pdf_url = reverse("transfer_download_pdf", kwargs={"pk": record_id})
        pdf_resp = client.get(pdf_url)
        assert pdf_resp.status_code == 200
        assert pdf_resp["Content-Type"] == "application/pdf"
        assert "Transfer_Order_" in pdf_resp["Content-Disposition"]
        assert "X-Verification-Hash" in pdf_resp
