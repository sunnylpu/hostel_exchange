import pytest
from django.db import IntegrityError
from django.utils import timezone
from apps.accounts.models import User, UserRole
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.inventory.adapters import P03InventoryAdapter

@pytest.mark.django_db
class TestInventoryInvariants:
    @pytest.fixture(autouse=True)
    def setup_inventory(self):
        self.institution = "LPU_MAIN"
        self.hostel = Hostel.objects.create(
            institution_id=self.institution,
            name="Boys Hostel 1",
            code="BH-1",
            gender_segregation=GenderCategory.MALE
        )
        self.block = Block.objects.create(
            institution_id=self.institution,
            hostel=self.hostel,
            name="Block A",
            code="A"
        )
        self.room = Room.objects.create(
            institution_id=self.institution,
            block=self.block,
            room_number="101",
            category=RoomCategory.STANDARD_DOUBLE,
            capacity=2
        )
        self.bed_a = Bed.objects.create(
            institution_id=self.institution,
            room=self.room,
            bed_code="Bed-A"
        )
        self.bed_b = Bed.objects.create(
            institution_id=self.institution,
            room=self.room,
            bed_code="Bed-B"
        )
        self.student_1 = User.objects.create_user(
            username="stu1",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311001"
        )
        self.student_2 = User.objects.create_user(
            username="stu2",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311002"
        )

    def test_single_occupant_per_bed_invariant(self):
        """Proves that double-booking a single bed is structurally impossible at DB level."""
        BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_a,
            student=self.student_1,
            is_active=True
        )

        with pytest.raises(IntegrityError):
            # Attempt to allocate student_2 to the same Bed A while active
            BedOccupancy.objects.create(
                institution_id=self.institution,
                bed=self.bed_a,
                student=self.student_2,
                is_active=True
            )

    def test_single_bed_per_student_invariant(self):
        """Proves that a student cannot simultaneously hold two active beds."""
        BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_a,
            student=self.student_1,
            is_active=True
        )

        with pytest.raises(IntegrityError):
            # Attempt to allocate bed_b to student_1 while bed_a is still active
            BedOccupancy.objects.create(
                institution_id=self.institution,
                bed=self.bed_b,
                student=self.student_1,
                is_active=True
            )

    def test_vacated_bed_can_be_reallocated(self):
        """Vacating a bed (is_active=False) enables another student to occupy it."""
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_a,
            student=self.student_1,
            is_active=True
        )
        # Vacate
        occ.is_active = False
        occ.vacated_at = timezone.now()
        occ.save()

        # student_2 can now occupy bed_a
        new_occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_a,
            student=self.student_2,
            is_active=True
        )
        assert new_occ.is_active is True

    def test_p03_inventory_adapter(self):
        """Tests adapter lookup for active student bed."""
        occ = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed_a,
            student=self.student_1,
            is_active=True
        )
        queried_occ = P03InventoryAdapter.get_student_active_occupancy(self.student_1)
        assert queried_occ is not None
        assert queried_occ.id == occ.id
        assert queried_occ.bed == self.bed_a

        occupant = P03InventoryAdapter.get_bed_current_occupant(self.bed_a)
        assert occupant == self.student_1
