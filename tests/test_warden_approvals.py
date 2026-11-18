import pytest
from datetime import timedelta
from django.utils import timezone
from django.test import Client
from django.urls import reverse
from apps.accounts.models import User, UserRole, WardenProfile, StudentProfile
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
from apps.approvals.models import ApprovalRecord, ApprovalDecision
from apps.approvals.services.approval_service import ApprovalRoutingService
from apps.core.exceptions import (
    UnauthorizedParticipantException,
    PolicyViolationException,
    P04BaseException
)

@pytest.mark.django_db
class TestWardenApprovals:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.institution = "LPU_MAIN"
        self.policy = PolicyRule.objects.create(
            institution_id=self.institution,
            cooling_off_days=0,
            proposal_ttl_hours=48,
            max_chain_length=5,
            is_active=True
        )
        self.hostel1 = Hostel.objects.create(
            institution_id=self.institution,
            name="Boys Hostel 1",
            code="BH-1",
            gender_segregation=GenderCategory.MALE
        )
        self.hostel2 = Hostel.objects.create(
            institution_id=self.institution,
            name="Boys Hostel 2",
            code="BH-2",
            gender_segregation=GenderCategory.MALE
        )
        self.block1 = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel1,
            name="Block A",
            code="A"
        )
        self.block2 = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel2,
            name="Block B",
            code="B"
        )
        self.room1 = Room.objects.create(
            institution_id=self.institution,
            block=self.block1,
            room_number="101"
        )
        self.room2 = Room.objects.create(
            institution_id=self.institution,
            block=self.block1,
            room_number="102"
        )
        self.room3 = Room.objects.create(
            institution_id=self.institution,
            block=self.block2,
            room_number="201"
        )
        self.bed1 = Bed.objects.create(institution_id=self.institution, room=self.room1, bed_code="A")
        self.bed2 = Bed.objects.create(institution_id=self.institution, room=self.room2, bed_code="A")
        self.bed3 = Bed.objects.create(institution_id=self.institution, room=self.room3, bed_code="A")

        # Staff users
        self.chief_warden = User.objects.create_user(
            username="chief",
            institution_id=self.institution,
            role=UserRole.CHIEF_WARDEN,
            is_staff=True
        )
        self.warden_bh1 = User.objects.create_user(
            username="warden_h1",
            institution_id=self.institution,
            role=UserRole.HOSTEL_WARDEN,
            is_staff=True
        )
        WardenProfile.objects.create(
            institution_id=self.institution,
            user=self.warden_bh1,
            assigned_hostel=self.hostel1
        )

        self.warden_bh2 = User.objects.create_user(
            username="warden_h2",
            institution_id=self.institution,
            role=UserRole.HOSTEL_WARDEN,
            is_staff=True
        )
        WardenProfile.objects.create(
            institution_id=self.institution,
            user=self.warden_bh2,
            assigned_hostel=self.hostel2
        )

        # Students
        self.s1 = User.objects.create_user(username="stu_1", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311201")
        self.s2 = User.objects.create_user(username="stu_2", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311202")
        self.s3 = User.objects.create_user(username="stu_3", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311203")

    def _build_intra_hostel_proposal(self):
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.s1,
            current_bed=self.bed1,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.s2,
            current_bed=self.bed2,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        prop = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.PENDING_WARDEN_APPROVAL,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=prop,
            request=req1,
            student=self.s1,
            from_bed=self.bed1,
            to_bed=self.bed2,
            rotation_order=1,
            decision=ParticipantDecision.ACCEPT
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=prop,
            request=req2,
            student=self.s2,
            from_bed=self.bed2,
            to_bed=self.bed1,
            rotation_order=2,
            decision=ParticipantDecision.ACCEPT
        )
        return prop, req1, req2

    def _build_cross_hostel_proposal(self):
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.s1,
            current_bed=self.bed1,  # In BH-1
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        req3 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.s3,
            current_bed=self.bed3,  # In BH-2
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        prop = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.PENDING_WARDEN_APPROVAL,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=prop,
            request=req1,
            student=self.s1,
            from_bed=self.bed1,
            to_bed=self.bed3,
            rotation_order=1,
            decision=ParticipantDecision.ACCEPT
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=prop,
            request=req3,
            student=self.s3,
            from_bed=self.bed3,
            to_bed=self.bed1,
            rotation_order=2,
            decision=ParticipantDecision.ACCEPT
        )
        return prop, req1, req3

    def test_assigned_hostel_warden_approves_intra_hostel_swap(self):
        """FR-05: Assigned hostel warden approves intra-hostel swap with mandatory remarks."""
        prop, req1, req2 = self._build_intra_hostel_proposal()
        proposal, record = ApprovalRoutingService.process_approval_action(
            proposal_id=str(prop.id),
            approver=self.warden_bh1,
            decision="APPROVE",
            remarks="Verified room conditions and resident consent. Approved."
        )
        assert proposal.status == ProposalStatus.APPROVED
        assert record.decision == ApprovalDecision.APPROVE
        assert record.is_cross_hostel is False
        assert record.approver == self.warden_bh1

    def test_assigned_hostel_warden_rejects_intra_hostel_swap(self):
        """FR-05: Rejection unlocks participant requests back to OPEN and logs remarks."""
        prop, req1, req2 = self._build_intra_hostel_proposal()
        proposal, record = ApprovalRoutingService.process_approval_action(
            proposal_id=str(prop.id),
            approver=self.warden_bh1,
            decision="REJECT",
            remarks="Roommate conflict unresolved. Denied transfer."
        )
        assert proposal.status == ProposalStatus.REJECTED_BY_AUTHORITY
        assert record.decision == ApprovalDecision.REJECT

        # Assert requests unlocked back to OPEN
        req1.refresh_from_db()
        req2.refresh_from_db()
        assert req1.status == ExchangeRequestStatus.OPEN
        assert req2.status == ExchangeRequestStatus.OPEN

    def test_warden_outside_assigned_hostel_scope_is_forbidden(self):
        """FR-05: Warden assigned to BH-2 cannot act on an intra-hostel swap in BH-1."""
        prop, _, _ = self._build_intra_hostel_proposal()
        with pytest.raises(UnauthorizedParticipantException) as exc:
            ApprovalRoutingService.process_approval_action(
                proposal_id=str(prop.id),
                approver=self.warden_bh2,  # Assigned to BH-2
                decision="APPROVE",
                remarks="Attempted cross-scope approval"
            )
        assert "Forbidden" in str(exc.value)

    def test_single_hostel_warden_cannot_act_on_cross_hostel_swap(self):
        """FR-05: Single hostel warden cannot approve a cross-hostel swap (requires Chief Warden)."""
        prop, _, _ = self._build_cross_hostel_proposal()
        with pytest.raises(UnauthorizedParticipantException) as exc:
            ApprovalRoutingService.process_approval_action(
                proposal_id=str(prop.id),
                approver=self.warden_bh1,
                decision="APPROVE",
                remarks="Attempted unauthorized cross-hostel approval"
            )
        assert "Chief Warden" in str(exc.value)

    def test_chief_warden_approves_cross_hostel_swap(self):
        """FR-05: Chief Warden has campus-wide authority to approve cross-hostel swaps."""
        prop, _, _ = self._build_cross_hostel_proposal()
        proposal, record = ApprovalRoutingService.process_approval_action(
            proposal_id=str(prop.id),
            approver=self.chief_warden,
            decision="APPROVE",
            remarks="Chief Warden campus-wide clearance granted."
        )
        assert proposal.status == ProposalStatus.APPROVED
        assert record.is_cross_hostel is True
        assert record.approver == self.chief_warden

    def test_empty_remarks_rejected(self):
        """FR-05: Mandatory remarks required for both approval and rejection."""
        prop, _, _ = self._build_intra_hostel_proposal()
        with pytest.raises(P04BaseException) as exc:
            ApprovalRoutingService.process_approval_action(
                proposal_id=str(prop.id),
                approver=self.warden_bh1,
                decision="APPROVE",
                remarks="   "  # Empty remarks!
            )
        assert "Mandatory written remarks" in str(exc.value)

    def test_pre_approval_erp_hold_blocks_approval(self):
        """FR-05: Real-time ERP hold re-verification blocks approval if participant has hold."""
        # Create student with fee hold (registration ending in 888)
        s_fee = User.objects.create_user(
            username="stu_fee_hold",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="123118885"
        )
        req_fee = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s_fee,
            current_bed=self.bed2,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.s1,
            current_bed=self.bed1,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        prop = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.PENDING_WARDEN_APPROVAL,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=prop,
            request=req1,
            student=self.s1,
            from_bed=self.bed1,
            to_bed=self.bed2,
            rotation_order=1,
            decision=ParticipantDecision.ACCEPT
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=prop,
            request=req_fee,
            student=s_fee,
            from_bed=self.bed2,
            to_bed=self.bed1,
            rotation_order=2,
            decision=ParticipantDecision.ACCEPT
        )

        with pytest.raises(PolicyViolationException) as exc:
            ApprovalRoutingService.process_approval_action(
                proposal_id=str(prop.id),
                approver=self.warden_bh1,
                decision="APPROVE",
                remarks="Approved"
            )
        assert "fee clearance failed" in str(exc.value).lower()

    def test_rest_api_warden_queue_and_action(self):
        prop, _, _ = self._build_intra_hostel_proposal()
        client = Client()
        client.force_login(self.warden_bh1)

        # GET /api/v1/approvals/queue/
        queue_url = reverse("warden_approval_queue")
        queue_resp = client.get(queue_url)
        assert queue_resp.status_code == 200
        assert len(queue_resp.json()) == 1

        # POST /api/v1/approvals/{id}/action/
        action_url = reverse("warden_approval_action", kwargs={"pk": prop.id})
        action_resp = client.post(
            action_url,
            data={"decision": "APPROVE", "remarks": "Approved by hostel warden via REST API"},
            content_type="application/json"
        )
        assert action_resp.status_code == 200
        assert action_resp.json()["proposal"]["status"] == ProposalStatus.APPROVED
        assert action_resp.json()["approval_record"]["decision"] == "APPROVE"
