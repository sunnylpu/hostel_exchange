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
    ProposalStatus
)
from apps.matching.services import MatchingEngineService
from apps.matching.graph import PreferenceGraphBuilder
from apps.matching.algorithms import DepthBoundedCycleDetector

@pytest.mark.django_db
class TestCycleDetector:
    @pytest.fixture(autouse=True)
    def setup_campus(self):
        self.institution = "LPU_MAIN"
        self.policy = PolicyRule.objects.create(
            institution_id=self.institution,
            cooling_off_days=0,  # Disabled for cycle tests
            proposal_ttl_hours=48,
            max_chain_length=5,
            is_active=True
        )
        self.hostel_a = Hostel.objects.create(
            institution_id=self.institution,
            name="Hostel Alpha",
            code="HA",
            gender_segregation=GenderCategory.MALE
        )
        self.hostel_b = Hostel.objects.create(
            institution_id=self.institution,
            name="Hostel Beta",
            code="HB",
            gender_segregation=GenderCategory.MALE
        )
        self.block_a = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel_a,
            name="Block A",
            code="A"
        )
        self.block_b = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel_b,
            name="Block B",
            code="B"
        )

    def _create_student_and_bed(self, idx: int, hostel, room_cat=RoomCategory.STANDARD_SINGLE):
        room = Room.objects.create(
            institution_id=self.institution,
            block=hostel.blocks.first(),
            room_number=f"R-{idx}",
            category=room_cat
        )
        bed = Bed.objects.create(
            institution_id=self.institution,
            room=room,
            bed_code="A"
        )
        student = User.objects.create_user(
            username=f"student_{idx}",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number=f"12311{idx:03d}"
        )
        StudentProfile.objects.create(
            institution_id=self.institution,
            user=student,
            gender="M"
        )
        BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=bed,
            student=student,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=60)
        )
        return student, bed

    def test_direct_2party_swap_detection(self):
        """FR-03: Detects a 2-party direct mutual exchange (A -> B -> A)."""
        s1, b1 = self._create_student_and_bed(1, self.hostel_a)
        s2, b2 = self._create_student_and_bed(2, self.hostel_b)

        # Student 1 wants Hostel Beta (s2's hostel)
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s1,
            current_bed=b1,
            target_hostel_ids=[str(self.hostel_b.id)],
            status=ExchangeRequestStatus.OPEN
        )
        # Student 2 wants Hostel Alpha (s1's hostel)
        req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s2,
            current_bed=b2,
            target_hostel_ids=[str(self.hostel_a.id)],
            status=ExchangeRequestStatus.OPEN
        )

        res = MatchingEngineService.run_cycle_detection(self.institution, max_chain_length=5)
        assert res["cycles_found_count"] == 1
        cycle = res["ranked_cycles"][0]
        assert cycle["cycle_length"] == 2
        assert set(cycle["cycle_request_ids"]) == {str(req1.id), str(req2.id)}

    def test_multi_party_3party_cycle_detection(self):
        """FR-03: Detects a 3-party directed rotation cycle (S1 -> S2 -> S3 -> S1)."""
        s1, b1 = self._create_student_and_bed(10, self.hostel_a, RoomCategory.STANDARD_SINGLE)
        s2, b2 = self._create_student_and_bed(20, self.hostel_a, RoomCategory.AC_SINGLE)
        s3, b3 = self._create_student_and_bed(30, self.hostel_b, RoomCategory.STANDARD_DOUBLE)

        # S1 wants AC_SINGLE (held by S2)
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s1,
            current_bed=b1,
            target_room_types=["AC_1S"],
            status=ExchangeRequestStatus.OPEN
        )
        # S2 wants Hostel Beta (held by S3)
        req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s2,
            current_bed=b2,
            target_hostel_ids=[str(self.hostel_b.id)],
            status=ExchangeRequestStatus.OPEN
        )
        # S3 wants Hostel Alpha STANDARD_SINGLE (held by S1)
        req3 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s3,
            current_bed=b3,
            target_hostel_ids=[str(self.hostel_a.id)],
            target_room_types=["STANDARD_1S"],
            status=ExchangeRequestStatus.OPEN
        )

        res = MatchingEngineService.run_cycle_detection(self.institution, max_chain_length=5)
        assert res["cycles_found_count"] == 1
        cycle = res["ranked_cycles"][0]
        assert cycle["cycle_length"] == 3
        assert set(cycle["cycle_request_ids"]) == {str(req1.id), str(req2.id), str(req3.id)}

    def test_atomic_proposal_creation_and_request_locking(self):
        """FR-03 / Module M3: Atomically transitions requests to LOCKED_IN_PROPOSAL and creates Proposal."""
        s1, b1 = self._create_student_and_bed(101, self.hostel_a)
        s2, b2 = self._create_student_and_bed(102, self.hostel_b)

        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s1,
            current_bed=b1,
            target_hostel_ids=[str(self.hostel_b.id)],
            status=ExchangeRequestStatus.OPEN
        )
        req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=s2,
            current_bed=b2,
            target_hostel_ids=[str(self.hostel_a.id)],
            status=ExchangeRequestStatus.OPEN
        )

        res = MatchingEngineService.run_cycle_detection(
            self.institution,
            max_chain_length=5,
            auto_lock_top=True
        )
        assert res["proposals_created_count"] == 1
        proposal_id = res["created_proposal_ids"][0]

        proposal = ExchangeProposal.objects.get(id=proposal_id)
        assert proposal.status == ProposalStatus.PENDING_ACCEPTANCE
        assert proposal.cycle_length == 2
        assert proposal.participants.count() == 2

        # Verify requests are atomically locked
        req1.refresh_from_db()
        req2.refresh_from_db()
        assert req1.status == ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        assert req2.status == ExchangeRequestStatus.LOCKED_IN_PROPOSAL

        # Verify participant bed rotation mapping:
        p1 = proposal.participants.get(student=s1)
        p2 = proposal.participants.get(student=s2)
        assert p1.from_bed == b1
        assert p1.to_bed == b2
        assert p2.from_bed == b2
        assert p2.to_bed == b1
