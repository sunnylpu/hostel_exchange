from typing import Optional
from apps.inventory.models import BedOccupancy, Bed
from apps.accounts.models import User

class P03InventoryAdapter:
    """
    Interface adapter for P03: Hostel Allocation and Roommate Matching system.
    Provides read access to active student bed allocations and facilitates atomic sync.
    """

    @staticmethod
    def get_student_active_occupancy(student: User) -> Optional[BedOccupancy]:
        """Returns the active BedOccupancy for the given student, if any."""
        return BedOccupancy.objects.filter(student=student, is_active=True).select_related(
            "bed", "bed__room", "bed__room__block", "bed__room__block__hostel"
        ).first()

    @staticmethod
    def get_bed_current_occupant(bed: Bed) -> Optional[User]:
        """Returns the active student occupant of a bed."""
        occupancy = BedOccupancy.objects.filter(bed=bed, is_active=True).select_related("student").first()
        return occupancy.student if occupancy else None
