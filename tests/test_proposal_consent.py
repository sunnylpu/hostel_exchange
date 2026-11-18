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
from apps.exchanges.services.proposal_service import ProposalConsentService
from apps.exchanges.tasks import sweep_expired_proposals
from apps.core.exceptions import (
    ProposalExpiredException,
    UnauthorizedParticipantException,
    P04BaseException
)

@pytest.mark.django_db
class TestProposalConsentWorkflow:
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
        self.hostel = Hostel.objects.create(
            institution_id=self.institution,
            name="Hostel Alpha",
            code="HA",
            gender_segregation=GenderCategory.MALE
        )
        self.block = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel,
            name="Block A",
            code="A"
        )
        self.room1 = Room.objects.create(
            institution_id=self.institution,
            block=self.block,
            room_number="101"
        )
        self.room2 = Room.objects.create(
            institution_id=self.institution,
            block=self.block,
            room_number="102"
        )
        self.bed1 = Bed.objects.create(
            institution_id=self.institution,
            room=self.room1,
            bed_code="A"
        )
        self.bed2 = Bed.objects.create(
            institution_id=self.institution,
            room=self.room2,
            bed_code="A"
        )

        self.student1 = User.objects.create_user(
            username="voter_1",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311101"
        )
        self.student2 = User.objects.create_user(
            username="voter_2",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311102"
        )
        self.student_outsider = User.objects.create_user(
            username="outsider",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311103"
        )

        self.req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.student1,
            current_bed=self.bed1,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        self.req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.student2,
            current_bed=self.bed2,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )

        # Create active proposal
        self.proposal = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.PENDING_ACCEPTANCE,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        self.p1 = ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=self.proposal,
            request=self.req1,
            student=self.student1,
            from_bed=self.bed1,
            to_bed=self.bed2,
            rotation_order=1
        )
        self.p2 = ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=self.proposal,
            request=self.req2,
            student=self.student2,
            from_bed=self.bed2,
            to_bed=self.bed1,
            rotation_order=2
        )

    def test_unanimous_accept_consensus(self):
        """FR-04: When all N participants vote ACCEPT, proposal moves to PENDING_WARDEN_APPROVAL."""
        # 1st participant accepts
        ProposalConsentService.record_decision(
            proposal_id=str(self.proposal.id),
            student=self.student1,
            decision="ACCEPT"
        )
        self.proposal.refresh_from_db()
        assert self.proposal.status == ProposalStatus.PENDING_ACCEPTANCE
        self.p1.refresh_from_db()
        assert self.p1.decision == ParticipantDecision.ACCEPT

        # 2nd participant accepts (100% consensus reached)
        ProposalConsentService.record_decision(
            proposal_id=str(self.proposal.id),
            student=self.student2,
            decision="ACCEPT"
        )
        self.proposal.refresh_from_db()
        assert self.proposal.status == ProposalStatus.PENDING_WARDEN_APPROVAL
        self.p2.refresh_from_db()
        assert self.p2.decision == ParticipantDecision.ACCEPT

    def test_single_decline_aborts_proposal(self):
        """FR-04: Any single DECLINE marks proposal REJECTED_BY_PARTICIPANT, decliner WITHDRAWN, others OPEN."""
        ProposalConsentService.record_decision(
            proposal_id=str(self.proposal.id),
            student=self.student1,
            decision="DECLINE"
        )
        self.proposal.refresh_from_db()
        assert self.proposal.status == ProposalStatus.REJECTED_BY_PARTICIPANT

        # Declining student's request becomes WITHDRAWN
        self.req1.refresh_from_db()
        assert self.req1.status == ExchangeRequestStatus.WITHDRAWN

        # Other participant's request safely unlocked back to OPEN
        self.req2.refresh_from_db()
        assert self.req2.status == ExchangeRequestStatus.OPEN

    def test_late_decision_after_expiration_raises_error(self):
        """FR-04: Late responses after expires_at return HTTP 410 Gone / ProposalExpiredException."""
        self.proposal.expires_at = timezone.now() - timedelta(minutes=5)
        self.proposal.save()

        with pytest.raises(ProposalExpiredException):
            ProposalConsentService.record_decision(
                proposal_id=str(self.proposal.id),
                student=self.student1,
                decision="ACCEPT"
            )

        # Confirm requests unlocked
        self.req1.refresh_from_db()
        assert self.req1.status == ExchangeRequestStatus.OPEN

    def test_unauthorized_student_cannot_vote(self):
        with pytest.raises(UnauthorizedParticipantException):
            ProposalConsentService.record_decision(
                proposal_id=str(self.proposal.id),
                student=self.student_outsider,
                decision="ACCEPT"
            )

    def test_celery_beat_expiry_sweeper(self):
        """FR-04: Periodic background sweeper expires pending proposals past TTL and unlocks requests."""
        self.proposal.expires_at = timezone.now() - timedelta(minutes=10)
        self.proposal.save()

        result_msg = sweep_expired_proposals()
        assert "Successfully swept 1 expired" in result_msg

        self.proposal.refresh_from_db()
        assert self.proposal.status == ProposalStatus.EXPIRED

        self.req1.refresh_from_db()
        self.req2.refresh_from_db()
        assert self.req1.status == ExchangeRequestStatus.OPEN
        assert self.req2.status == ExchangeRequestStatus.OPEN

    def test_rest_api_proposal_voting(self):
        client = Client()
        client.force_login(self.student1)

        # GET /api/v1/proposals/me/
        list_url = reverse("proposals_student_me")
        resp = client.get(list_url)
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        assert resp.json()[0]["id"] == str(self.proposal.id)

        # POST /api/v1/proposals/{id}/decision/
        vote_url = reverse("proposal_decision", kwargs={"pk": self.proposal.id})
        vote_resp = client.post(
            vote_url,
            data={"decision": "ACCEPT"},
            content_type="application/json"
        )
        assert vote_resp.status_code == 200
        assert vote_resp.json()["status"] == ProposalStatus.PENDING_ACCEPTANCE
