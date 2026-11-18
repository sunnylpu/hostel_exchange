from django.contrib.auth.models import AbstractUser
from django.db import models
from apps.core.models import TenantAwareModel

class UserRole(models.TextChoices):
    STUDENT = "STUDENT", "Student Resident"
    HOSTEL_WARDEN = "HOSTEL_WARDEN", "Hostel Warden"
    CHIEF_WARDEN = "CHIEF_WARDEN", "Chief Warden"
    HOSTEL_ADMIN = "HOSTEL_ADMIN", "Hostel Administrator"
    DEAN_SW = "DEAN_SW", "Dean of Student Welfare"

class User(AbstractUser, TenantAwareModel):
    role = models.CharField(
        max_length=32,
        choices=UserRole.choices,
        default=UserRole.STUDENT,
        db_index=True
    )
    registration_number = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        db_index=True,
        help_text="Student registration number (e.g. 12311029)"
    )
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    is_totp_enabled = models.BooleanField(
        default=False,
        help_text="Mandatory TOTP MFA for Warden, Chief Warden, and Admin roles"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution_id", "registration_number"],
                condition=models.Q(registration_number__isnull=False),
                name="unique_reg_no_per_institution"
            )
        ]

    def __str__(self):
        reg = f" ({self.registration_number})" if self.registration_number else ""
        return f"{self.username}{reg} [{self.get_role_display()}]"

    @property
    def is_student(self):
        return self.role == UserRole.STUDENT

    @property
    def is_hostel_warden(self):
        return self.role == UserRole.HOSTEL_WARDEN

    @property
    def is_chief_warden(self):
        return self.role == UserRole.CHIEF_WARDEN

    @property
    def is_hostel_admin(self):
        return self.role == UserRole.HOSTEL_ADMIN

    @property
    def is_dean_sw(self):
        return self.role == UserRole.DEAN_SW

class StudentProfile(TenantAwareModel):
    GENDER_CHOICES = [
        ("M", "Male"),
        ("F", "Female"),
        ("O", "Other"),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default="M")
    academic_programme = models.CharField(max_length=128, default="B.Tech Computer Science & Engineering")
    year_of_study = models.PositiveSmallIntegerField(default=1)

    def __str__(self):
        return f"Student Profile: {self.user.username} ({self.get_gender_display()}, Year {self.year_of_study})"

class WardenProfile(TenantAwareModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="warden_profile")
    assigned_hostel = models.ForeignKey(
        "inventory.Hostel",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_wardens",
        help_text="Assigned hostel for intra-hostel approvals (blank for Chief Warden)"
    )

    def __str__(self):
        hostel_name = self.assigned_hostel.name if self.assigned_hostel else "All Campus Hostels (Chief Warden)"
        return f"Warden: {self.user.username} -> {hostel_name}"
