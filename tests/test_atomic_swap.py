import pytest
from datetime import timedelta
from django.utils import timezone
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
from apps.transfers.services.atomic_swap_service import AtomicSwapExecutor
from apps.core.exceptions import (
    ConcurrencyConflictException,
    P04BaseException
)

@pytest.mark.django_db
class TestAtomicSwapExecutor:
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
            name="Hostel Gamma",
            code="HG",
            gender_segregation=GenderCategory.MALE
        )
        self.block = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel,
            name="Block A",
            code="A"
        )
        self.room1 = Room.objects.create(institution_id=self.institution, block=self.block, room_number="101")
        self.room2 = Room.objects.create(institution_id=self.institution, block=self.block, room_number="102")
        self.room3 = Room.objects.create(institution_id=self.institution, block=self.block, room_number="103")

        self.bed1 = Bed.objects.create(institution_id=self.institution, room=self.room1, bed_code="A")
        self.bed2 = Bed.objects.create(institution_id=self.institution, room=self.room2, bed_code="A")
        self.bed3 = Bed.objects.create(institution_id=self.institution, room=self.room3, bed_code="A")

        self.s1 = User.objects.create_user(username="swap_s1", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311301")
        self.s2 = User.objects.create_user(username="swap_s2", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311302")
        self.s3 = User.objects.create_user(username="swap_s3", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311303")

        # Initial active occupancies
        self.occ1 = BedOccupancy.objects.create(institution_id=self.institution, bed=self.bed1, student=self.s1, is_active=True)
        self.occ2 = BedOccupancy.objects.create(institution_id=self.institution, bed=self.bed2, student=self.s2, is_active=True)
        self.occ3 = BedOccupancy.objects.create(institution_id=self.institution, bed=self.bed3, student=self.s3, is_active=True)

        # Requests
        self.req1 = ExchangeRequest.objects.create(institution_id=self.institution, student=self.s1, current_bed=self.bed1, status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL)
        self.req2 = ExchangeRequest.objects.create(institution_id=self.institution, student=self.s2, current_bed=self.bed2, status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL)
        self.req3 = ExchangeRequest.objects.create(institution_id=self.institution, student=self.s3, current_bed=self.bed3, status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL)

        # 3-way rotation proposal: s1 -> bed2, s2 -> bed3, s3 -> bed1
        self.proposal = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=3,
            status=ProposalStatus.APPROVED,  # Approved by Warden
            expires_at=timezone.now() + timedelta(hours=48)
        )
        ProposalParticipant.objects.create(institution_id=self.institution, proposal=self.proposal, request=self.req1, student=self.s1, from_bed=self.bed1, to_bed=self.bed2, rotation_order=1, decision=ParticipantDecision.ACCEPT)
        ProposalParticipant.objects.create(institution_id=self.institution, proposal=self.proposal, request=self.req2, student=self.s2, from_bed=self.bed2, to_bed=self.bed3, rotation_order=2, decision=ParticipantDecision.ACCEPT)
        ProposalParticipant.objects.create(institution_id=self.institution, proposal=self.proposal, request=self.req3, student=self.s3, from_bed=self.bed3, to_bed=self.bed1, rotation_order=3, decision=ParticipantDecision.ACCEPT)

    def test_deadlock_free_atomic_swap_execution(self):
        """FR-06: Commits 3-party bed rotation atomically and updates occupancy state."""
        prop, records = AtomicSwapExecutor.execute_swap(
            proposal_id=str(self.proposal.id),
            auto_dispatch_pdf=True
        )

        assert prop.status == ProposalStatus.EXECUTED
        assert len(records) == 3

        # Verify old occupancies deactivated
        self.occ1.refresh_from_db()
        self.occ2.refresh_from_db()
        self.occ3.refresh_from_db()
        assert self.occ1.is_active is False
        assert self.occ2.is_active is False
        assert self.occ3.is_active is False
        assert self.occ1.vacated_at is not None

        # Verify new occupancies: s1 -> bed2, s2 -> bed3, s3 -> bed1
        new_occ_s1 = BedOccupancy.objects.get(student=self.s1, is_active=True)
        new_occ_s2 = BedOccupancy.objects.get(student=self.s2, is_active=True)
        new_occ_s3 = BedOccupancy.objects.get(student=self.s3, is_active=True)
        assert new_occ_s1.bed == self.bed2
        assert new_occ_s2.bed == self.bed3
        assert new_occ_s3.bed == self.bed1

        # Verify request statuses updated to COMPLETED
        self.req1.refresh_from_db()
        self.req2.refresh_from_db()
        self.req3.refresh_from_db()
        assert self.req1.status == ExchangeRequestStatus.COMPLETED
        assert self.req2.status == ExchangeRequestStatus.COMPLETED
        assert self.req3.status == ExchangeRequestStatus.COMPLETED

        # Verify TransferRecord rows
        assert TransferRecord.objects.filter(proposal=self.proposal).count() == 3
        r1 = TransferRecord.objects.get(student=self.s1)
        assert r1.old_bed == self.bed1
        assert r1.new_bed == self.bed2
        assert r1.verification_hash != ""

    def test_unapproved_proposal_cannot_be_executed(self):
        self.proposal.status = ProposalStatus.PENDING_ACCEPTANCE
        self.proposal.save()

        with pytest.raises(P04BaseException) as exc:
            AtomicSwapExecutor.execute_swap(proposal_id=str(self.proposal.id))
        assert "APPROVED status" in str(exc.value)

    def test_concurrency_drift_triggers_atomic_rollback(self):
        """FR-06 (3.2.6.5): Precondition failure rolls back transaction and sets INVALIDATED_CONFLICT."""
        # Simulate race condition: student 1 vacated their bed prior to atomic swap
        self.occ1.is_active = False
        self.occ1.save()

        with pytest.raises(ConcurrencyConflictException) as exc:
            AtomicSwapExecutor.execute_swap(proposal_id=str(self.proposal.id))
        assert "Precondition failed" in str(exc.value)

        # Verify 100% atomic rollback: student 2 and 3 beds were NOT changed
        self.occ2.refresh_from_db()
        self.occ3.refresh_from_db()
        assert self.occ2.is_active is True
        assert self.occ2.bed == self.bed2
        assert self.occ3.is_active is True
        assert self.occ3.bed == self.bed3

        # Verify proposal marked INVALIDATED_CONFLICT
        self.proposal.refresh_from_db()
        assert self.proposal.status == ProposalStatus.INVALIDATED_CONFLICT

        # No transfer records created
        assert TransferRecord.objects.filter(proposal=self.proposal).count() == 0
