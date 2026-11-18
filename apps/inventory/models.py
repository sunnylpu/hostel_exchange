from django.db import models
from django.utils import timezone
from apps.core.models import TenantAwareModel
from apps.accounts.models import User

class GenderCategory(models.TextChoices):
    MALE = "M", "Male"
    FEMALE = "F", "Female"
    COED = "COED", "Co-Educational"

class RoomCategory(models.TextChoices):
    STANDARD_SINGLE = "STANDARD_1S", "Standard Single Seater"
    STANDARD_DOUBLE = "STANDARD_2S", "Standard Double Seater"
    STANDARD_TRIPLE = "STANDARD_3S", "Standard Triple Seater"
    AC_SINGLE = "AC_1S", "Air-Conditioned Single Seater"
    AC_DOUBLE = "AC_2S", "Air-Conditioned Double Seater"
    AC_TRIPLE = "AC_3S", "Air-Conditioned Triple Seater"

class Hostel(TenantAwareModel):
    name = models.CharField(max_length=128)
    code = models.CharField(max_length=32, db_index=True)
    gender_segregation = models.CharField(
        max_length=8,
        choices=GenderCategory.choices,
        default=GenderCategory.MALE
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution_id", "code"],
                name="unique_hostel_code_per_institution"
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.code}) - {self.get_gender_segregation_display()}"

class Block(TenantAwareModel):
    hostel = models.ForeignKey(Hostel, on_delete=models.CASCADE, related_name="blocks")
    name = models.CharField(max_length=64)
    code = models.CharField(max_length=32)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["hostel", "code"],
                name="unique_block_code_per_hostel"
            )
        ]

    def __str__(self):
        return f"{self.hostel.code} - Block {self.name}"

class Room(TenantAwareModel):
    block = models.ForeignKey(Block, on_delete=models.CASCADE, related_name="rooms")
    room_number = models.CharField(max_length=32)
    floor = models.PositiveSmallIntegerField(default=0)
    category = models.CharField(
        max_length=32,
        choices=RoomCategory.choices,
        default=RoomCategory.STANDARD_SINGLE
    )
    capacity = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["block", "room_number"],
                name="unique_room_number_per_block"
            )
        ]

    def __str__(self):
        return f"{self.block.hostel.code} | {self.block.name}-{self.room_number} ({self.get_category_display()})"

class Bed(TenantAwareModel):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="beds")
    bed_code = models.CharField(max_length=16, help_text="e.g. Bed A, Bed B")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["room", "bed_code"],
                name="unique_bed_code_per_room"
            )
        ]

    def __str__(self):
        return f"{self.room} - {self.bed_code}"

    @property
    def current_occupant(self):
        active_occ = self.occupancies.filter(is_active=True).first()
        return active_occ.student if active_occ else None

class BedOccupancy(TenantAwareModel):
    """
    Authoritative bed allocation record mirrored from P03.
    Guarantees the Single Bed Ownership Invariant:
    1. Exactly one active student per bed.
    2. Exactly one active bed per student.
    """
    bed = models.ForeignKey(Bed, on_delete=models.CASCADE, related_name="occupancies")
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="bed_occupancies")
    is_active = models.BooleanField(default=True, db_index=True)
    allocated_at = models.DateTimeField(default=timezone.now)
    vacated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["bed"],
                condition=models.Q(is_active=True),
                name="unique_active_occupant_per_bed"
            ),
            models.UniqueConstraint(
                fields=["student"],
                condition=models.Q(is_active=True),
                name="unique_active_bed_per_student"
            )
        ]

    def __str__(self):
        status = "Active" if self.is_active else f"Vacated ({self.vacated_at.strftime('%Y-%m-%d') if self.vacated_at else 'Historical'})"
        return f"Occupancy: {self.student.username} in {self.bed} [{status}]"
