from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import transaction
from apps.accounts.models import User, UserRole, StudentProfile, WardenProfile
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.policy.models import PolicyRule

class Command(BaseCommand):
    help = "Seeds initial campus hostels, blocks, rooms, beds, wardens, and resident students for Phase 1"

    def handle(self, *args, **options):
        institution_id = "LPU_MAIN"
        self.stdout.write(f"Starting seed process for institution: {institution_id}...")

        with transaction.atomic():
            # 1. Setup Default Policy
            policy, created = PolicyRule.objects.get_or_create(
                institution_id=institution_id,
                is_active=True,
                defaults={
                    "name": "LPU_STANDARD_HOSTEL_POLICY",
                    "cooling_off_days": 30,
                    "proposal_ttl_hours": 48,
                    "max_chain_length": 5,
                    "allow_cross_gender": False,
                    "auto_expire_hours": 720,
                }
            )
            self.stdout.write(self.style.SUCCESS(f"Policy active: {policy}"))

            # 2. Hostels
            hostels_spec = [
                ("BH-1", "Boys Hostel 1 (Dr. Kalam Hall)", GenderCategory.MALE),
                ("BH-2", "Boys Hostel 2 (Tagore Hall)", GenderCategory.MALE),
                ("GH-1", "Girls Hostel 1 (Sarojini Naidu Hall)", GenderCategory.FEMALE),
            ]
            hostel_objs = {}
            for code, name, gender in hostels_spec:
                h, _ = Hostel.objects.get_or_create(
                    institution_id=institution_id,
                    code=code,
                    defaults={"name": name, "gender_segregation": gender}
                )
                hostel_objs[code] = h

            # 3. Blocks, Rooms & Beds
            room_counter = 101
            all_beds = []
            for code, hostel in hostel_objs.items():
                for block_code in ["A", "B"]:
                    block, _ = Block.objects.get_or_create(
                        institution_id=institution_id,
                        hostel=hostel,
                        code=block_code,
                        defaults={"name": f"Block {block_code}"}
                    )
                    # Create 10 rooms per block
                    for r_idx in range(1, 11):
                        r_num = f"{r_idx:03d}"
                        cat = RoomCategory.STANDARD_DOUBLE if r_idx % 2 == 0 else RoomCategory.AC_SINGLE
                        cap = 2 if "2S" in cat else 1
                        room, _ = Room.objects.get_or_create(
                            institution_id=institution_id,
                            block=block,
                            room_number=r_num,
                            defaults={"category": cat, "capacity": cap, "floor": 1 if r_idx <= 5 else 2}
                        )
                        # Create beds
                        bed_letters = ["A", "B"] if cap == 2 else ["A"]
                        for letter in bed_letters:
                            bed, _ = Bed.objects.get_or_create(
                                institution_id=institution_id,
                                room=room,
                                bed_code=f"Bed-{letter}"
                            )
                            all_beds.append(bed)

            self.stdout.write(f"Total beds created/verified: {len(all_beds)}")

            # 4. Administrative Staff Users
            # 4.1 Hostel Administrator
            admin_user, _ = User.objects.get_or_create(
                username="admin_hostel",
                institution_id=institution_id,
                defaults={
                    "email": "admin.hostel@edurev.lpu.in",
                    "role": UserRole.HOSTEL_ADMIN,
                    "is_staff": True,
                    "is_superuser": True,
                    "is_totp_enabled": True,
                }
            )
            admin_user.set_password("Admin@123")
            admin_user.save()

            # 4.2 Dean of Student Welfare
            dean_user, _ = User.objects.get_or_create(
                username="dean_sw",
                institution_id=institution_id,
                defaults={
                    "email": "dean.sw@edurev.lpu.in",
                    "role": UserRole.DEAN_SW,
                    "is_staff": False,
                    "is_totp_enabled": True,
                }
            )
            dean_user.set_password("Dean@123")
            dean_user.save()

            # 4.3 Chief Warden
            chief_user, _ = User.objects.get_or_create(
                username="chief_warden",
                institution_id=institution_id,
                defaults={
                    "email": "chief.warden@edurev.lpu.in",
                    "role": UserRole.CHIEF_WARDEN,
                    "is_staff": True,
                    "is_totp_enabled": True,
                }
            )
            chief_user.set_password("Chief@123")
            chief_user.save()
            WardenProfile.objects.get_or_create(user=chief_user, institution_id=institution_id, assigned_hostel=None)

            # 4.4 Hostel Wardens
            warden_configs = [
                ("warden_bh1", "warden.bh1@edurev.lpu.in", hostel_objs["BH-1"]),
                ("warden_bh2", "warden.bh2@edurev.lpu.in", hostel_objs["BH-2"]),
                ("warden_gh1", "warden.gh1@edurev.lpu.in", hostel_objs["GH-1"]),
            ]
            for w_name, w_email, h_obj in warden_configs:
                w_user, _ = User.objects.get_or_create(
                    username=w_name,
                    institution_id=institution_id,
                    defaults={
                        "email": w_email,
                        "role": UserRole.HOSTEL_WARDEN,
                        "is_staff": True,
                        "is_totp_enabled": True,
                    }
                )
                w_user.set_password("Warden@123")
                w_user.save()
                WardenProfile.objects.update_or_create(
                    user=w_user,
                    defaults={"institution_id": institution_id, "assigned_hostel": h_obj}
                )

            # 5. Seed 50 Student Residents with Realistic Allocations
            now = timezone.now()
            # Distribute 50 students across beds
            available_beds = Bed.objects.filter(institution_id=institution_id).order_by("id")
            
            for i in range(1, 51):
                username = f"student_{i:02d}"
                reg_no = f"12311{i:03d}"
                
                # Special hold cases
                if i in [46, 47, 48]:
                    reg_no = f"12311888{i}"  # Ends with 888 -> Fee hold
                elif i in [49, 50]:
                    reg_no = f"12311999{i}"  # Ends with 999 -> Disciplinary hold

                target_bed = available_beds[i - 1]
                hostel_gender = target_bed.room.block.hostel.gender_segregation
                student_gender = "F" if hostel_gender == GenderCategory.FEMALE else "M"

                student, _ = User.objects.get_or_create(
                    username=username,
                    institution_id=institution_id,
                    defaults={
                        "registration_number": reg_no,
                        "email": f"{username}@lpu.in",
                        "role": UserRole.STUDENT,
                        "phone_number": f"+9198765{i:05d}",
                    }
                )
                student.set_password("Student@123")
                student.save()

                StudentProfile.objects.update_or_create(
                    user=student,
                    defaults={
                        "institution_id": institution_id,
                        "gender": student_gender,
                        "academic_programme": "B.Tech Computer Science & Engineering",
                        "year_of_study": (i % 4) + 1
                    }
                )

                # Allocation date: students 41-45 were allocated 5 days ago (cooling-off active)
                if 41 <= i <= 45:
                    alloc_date = now - timedelta(days=5)
                else:
                    alloc_date = now - timedelta(days=45)

                BedOccupancy.objects.update_or_create(
                    bed=target_bed,
                    student=student,
                    is_active=True,
                    defaults={
                        "institution_id": institution_id,
                        "allocated_at": alloc_date
                    }
                )

            self.stdout.write(self.style.SUCCESS("Successfully seeded Phase 1 data:"))
            self.stdout.write("- 3 Hostels (BH-1, BH-2, GH-1) with Blocks, Rooms, Beds")
            self.stdout.write("- 1 Admin, 1 Dean, 1 Chief Warden, 3 Hostel Wardens")
            self.stdout.write("- 50 Student Residents (40 eligible, 5 in cooling-off, 3 fee-holds, 2 disciplinary-holds)")
