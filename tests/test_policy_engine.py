import pytest
from datetime import timedelta
from django.utils import timezone
from apps.accounts.models import User, UserRole, StudentProfile
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.policy.models import PolicyRule
from apps.policy.services import PolicyEngine

@pytest.mark.django_db
class TestPolicyEngine:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.institution = "LPU_MAIN"
        self.policy = PolicyRule.objects.create(
            institution_id=self.institution,
            cooling_off_days=30,
            proposal_ttl_hours=48,
            max_chain_length=5,
            is_active=True
        )
        self.hostel_boys = Hostel.objects.create(
            institution_id=self.institution,
            name="Boys Hostel 1",
            code="BH-1",
            gender_segregation=GenderCategory.MALE
        )
        self.hostel_girls = Hostel.objects.create(
            institution_id=self.institution,
            name="Girls Hostel 1",
            code="GH-1",
            gender_segregation=GenderCategory.FEMALE
        )
        self.block_b = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel_boys,
            name="Block A",
            code="A"
        )
        self.room_b = Room.objects.create(
            institution_id=self.institution,
            block=self.block_b,
            room_number="101",
            category=RoomCategory.STANDARD_SINGLE
        )
        self.bed_b = Bed.objects.create(
            institution_id=self.institution,
            room=self.room_b,
            bed_code="Bed-A"
        )

        # Eligible student (male, clear holds)
        self.student_male = User.objects.create_user(
            username="eligible_male",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311050"
        )
        StudentProfile.objects.create(
            institution_id=self.institution,
            user=self.student_male,
            gender="M"
        )

    def test_cooling_off_period_violation(self):
        """Student allocated only 5 days ago must be rejected due to active cooling-off."""
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_b,
            student=self.student_male,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=5)
        )
        result = PolicyEngine.validate_request_eligibility(
            student=self.student_male,
            current_occupancy=occ
        )
        assert result.is_eligible is False
        assert any("Cooling-off" in r for r in result.reasons)

    def test_cooling_off_period_passed(self):
        """Student allocated 40 days ago must pass cooling-off."""
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_b,
            student=self.student_male,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=40)
        )
        result = PolicyEngine.validate_request_eligibility(
            student=self.student_male,
            current_occupancy=occ
        )
        assert result.is_eligible is True
        assert len(result.reasons) == 0

    def test_gender_segregation_violation(self):
        """Male student targeting a female-only hostel must be rejected."""
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_b,
            student=self.student_male,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=40)
        )
        result = PolicyEngine.validate_request_eligibility(
            student=self.student_male,
            current_occupancy=occ,
            target_hostel_ids=[str(self.hostel_girls.id)]
        )
        assert result.is_eligible is False
        assert any("Gender segregation" in r for r in result.reasons)

    def test_fee_hold_rejection(self):
        """Student with fee dues (registration ending in 888) must be rejected."""
        fee_student = User.objects.create_user(
            username="fee_defaulter",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="123118889"
        )
        StudentProfile.objects.create(
            institution_id=self.institution,
            user=fee_student,
            gender="M"
        )
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_b,
            student=fee_student,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=40)
        )
        result = PolicyEngine.validate_request_eligibility(
            student=fee_student,
            current_occupancy=occ
        )
        assert result.is_eligible is False
        assert any("Fee clearance" in r for r in result.reasons)

    def test_disciplinary_hold_rejection(self):
        """Student with disciplinary hold (registration ending in 999) must be rejected."""
        disc_student = User.objects.create_user(
            username="disc_student",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="123119999"
        )
        StudentProfile.objects.create(
            institution_id=self.institution,
            user=disc_student,
            gender="M"
        )
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_b,
            student=disc_student,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=40)
        )
        result = PolicyEngine.validate_request_eligibility(
            student=disc_student,
            current_occupancy=occ
        )
        assert result.is_eligible is False
        assert any("Disciplinary hold" in r for r in result.reasons)

    def test_dynamic_policy_reconfiguration(self):
        """Externalized policy: changing cooling_off_days takes immediate effect."""
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_b,
            student=self.student_male,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=20)
        )
        # With default 30 days, 20 days is ineligible
        res1 = PolicyEngine.validate_request_eligibility(self.student_male, occ)
        assert res1.is_eligible is False

        # Update policy rule in database to 15 days
        self.policy.cooling_off_days = 15
        self.policy.save()

        # Re-evaluating now passes without code deployment
        res2 = PolicyEngine.validate_request_eligibility(self.student_male, occ)
        assert res2.is_eligible is True
