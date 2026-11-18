import pytest
from datetime import timedelta
from django.utils import timezone
from django.test import Client
from django.urls import reverse
from apps.accounts.models import User, UserRole, StudentProfile
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.policy.models import PolicyRule
from apps.exchanges.models import ExchangeRequest, ExchangeRequestStatus
from apps.exchanges.services.request_service import RequestLifecycleService
from apps.core.exceptions import (
    ActiveRequestConflictException,
    PolicyViolationException,
    RequestLockedException,
    P04BaseException
)

@pytest.mark.django_db
class TestRequestLifecycle:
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
        self.room1 = Room.objects.create(
            institution_id=self.institution,
            block=self.block,
            room_number="101",
            category=RoomCategory.STANDARD_SINGLE
        )
        self.room2 = Room.objects.create(
            institution_id=self.institution,
            block=self.block,
            room_number="102",
            category=RoomCategory.AC_SINGLE
        )
        self.bed1 = Bed.objects.create(
            institution_id=self.institution,
            room=self.room1,
            bed_code="Bed-A"
        )
        self.bed2 = Bed.objects.create(
            institution_id=self.institution,
            room=self.room2,
            bed_code="Bed-A"
        )

        self.student = User.objects.create_user(
            username="req_student",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311029"
        )
        StudentProfile.objects.create(
            institution_id=self.institution,
            user=self.student,
            gender="M"
        )

        # Allocate bed 40 days ago (cooling-off satisfied)
        self.occupancy = BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed1,
            student=self.student,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=40)
        )

    def test_create_valid_request(self):
        req = RequestLifecycleService.create_request(
            student=self.student,
            target_hostel_ids=[str(self.hostel.id)],
            target_room_types=["AC_1S"],
            reason_category="ACADEMIC",
            notes="Need AC room for intense summer study"
        )
        assert req.status == ExchangeRequestStatus.OPEN
        assert req.student == self.student
        assert req.current_bed == self.bed1
        assert "AC_1S" in req.target_room_types

    def test_single_active_request_invariant(self):
        """FR-01: Student cannot have more than 1 active request simultaneously."""
        RequestLifecycleService.create_request(
            student=self.student,
            target_hostel_ids=[str(self.hostel.id)]
        )

        with pytest.raises(ActiveRequestConflictException):
            RequestLifecycleService.create_request(
                student=self.student,
                target_hostel_ids=[str(self.hostel.id)]
            )

    def test_cooling_off_policy_rejection(self):
        """Student in cooling-off period must be rejected with PolicyViolationException."""
        cooling_student = User.objects.create_user(
            username="cooling_stu",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311030"
        )
        StudentProfile.objects.create(
            institution_id=self.institution,
            user=cooling_student,
            gender="M"
        )
        BedOccupancy.objects.create(
            institution_id=self.institution,
            bed=self.bed2,
            student=cooling_student,
            is_active=True,
            allocated_at=timezone.now() - timedelta(days=10)  # Only 10 days ago!
        )

        with pytest.raises(PolicyViolationException) as exc:
            RequestLifecycleService.create_request(
                student=cooling_student,
                target_hostel_ids=[str(self.hostel.id)]
            )
        assert len(exc.value.reasons) > 0
        assert any("Cooling-off" in r for r in exc.value.reasons)

    def test_update_open_request(self):
        req = RequestLifecycleService.create_request(
            student=self.student,
            target_hostel_ids=[str(self.hostel.id)],
            target_room_types=["STANDARD_1S"]
        )
        updated = RequestLifecycleService.update_request(
            request_id=str(req.id),
            student=self.student,
            target_room_types=["AC_1S"],
            notes="Updated preference to AC"
        )
        assert updated.target_room_types == ["AC_1S"]
        assert updated.notes == "Updated preference to AC"

    def test_withdraw_open_request(self):
        req = RequestLifecycleService.create_request(
            student=self.student,
            target_hostel_ids=[str(self.hostel.id)]
        )
        withdrawn = RequestLifecycleService.withdraw_request(
            request_id=str(req.id),
            student=self.student
        )
        assert withdrawn.status == ExchangeRequestStatus.WITHDRAWN

        # After withdrawal, student is free to submit a new request
        new_req = RequestLifecycleService.create_request(
            student=self.student,
            target_hostel_ids=[str(self.hostel.id)]
        )
        assert new_req.status == ExchangeRequestStatus.OPEN

    def test_locked_request_cannot_be_modified_or_withdrawn(self):
        req = RequestLifecycleService.create_request(
            student=self.student,
            target_hostel_ids=[str(self.hostel.id)]
        )
        # Lock in proposal
        req.status = ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        req.save()

        with pytest.raises(RequestLockedException):
            RequestLifecycleService.update_request(
                request_id=str(req.id),
                student=self.student,
                notes="Attempted modification while locked"
            )

        with pytest.raises(RequestLockedException):
            RequestLifecycleService.withdraw_request(
                request_id=str(req.id),
                student=self.student
            )

    def test_rest_api_request_flow(self):
        client = Client()
        client.force_login(self.student)

        # POST /api/v1/requests/
        create_url = reverse("request_list_create")
        resp = client.post(
            create_url,
            data={
                "target_hostel_ids": [str(self.hostel.id)],
                "target_room_types": ["AC_1S"],
                "reason_category": "MEDICAL",
                "notes": "Medical requirement"
            },
            content_type="application/json"
        )
        assert resp.status_code == 201
        req_id = resp.json()["id"]

        # GET /api/v1/requests/me/
        me_url = reverse("request_active_me")
        me_resp = client.get(me_url)
        assert me_resp.status_code == 200
        assert me_resp.json()["id"] == req_id

        # Conflict on 2nd POST: 409 Conflict
        second_resp = client.post(
            create_url,
            data={"target_hostel_ids": [str(self.hostel.id)]},
            content_type="application/json"
        )
        assert second_resp.status_code == 409
        assert second_resp.json()["error"] == "ACTIVE_REQUEST_CONFLICT"

        # PUT /api/v1/requests/{id}/
        detail_url = reverse("request_detail", kwargs={"pk": req_id})
        put_resp = client.put(
            detail_url,
            data={"target_room_types": ["STANDARD_2S"], "notes": "Changed mind"},
            content_type="application/json"
        )
        assert put_resp.status_code == 200
        assert put_resp.json()["notes"] == "Changed mind"

        # DELETE /api/v1/requests/{id}/
        del_resp = client.delete(detail_url)
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "WITHDRAWN"
