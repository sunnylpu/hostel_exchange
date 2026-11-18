import pytest
from datetime import timedelta
from django.utils import timezone
from django.test import Client
from django.urls import reverse
from apps.accounts.models import User, UserRole, StudentProfile, WardenProfile
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.policy.models import PolicyRule
from apps.exchanges.models import (
    ExchangeRequest,
    ExchangeRequestStatus,
    ExchangeProposal,
    ProposalStatus,
    ProposalParticipant,
    ParticipantDecision,
    ReasonCategory
)
from apps.approvals.models import ApprovalRecord, ApprovalDecision
from apps.transfers.models import TransferRecord

@pytest.mark.django_db
class TestUIViews:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.client = Client()
        self.institution = "LPU_MAIN"

        # 1. Hostels, Blocks, Rooms, Beds
        self.hostel_bh1 = Hostel.objects.create(
            institution_id=self.institution, name="Boys Hostel 1", code="BH-1", gender_segregation=GenderCategory.MALE
        )
        self.hostel_bh2 = Hostel.objects.create(
            institution_id=self.institution, name="Boys Hostel 2", code="BH-2", gender_segregation=GenderCategory.MALE
        )
        self.block1 = Block.objects.create(institution_id=self.institution, hostel=self.hostel_bh1, name="Block A", code="A")
        self.block2 = Block.objects.create(institution_id=self.institution, hostel=self.hostel_bh2, name="Block B", code="B")

        self.room1 = Room.objects.create(institution_id=self.institution, block=self.block1, room_number="101", category=RoomCategory.AC_SINGLE)
        self.room2 = Room.objects.create(institution_id=self.institution, block=self.block2, room_number="202", category=RoomCategory.AC_SINGLE)

        self.bed1 = Bed.objects.create(institution_id=self.institution, room=self.room1, bed_code="A")
        self.bed2 = Bed.objects.create(institution_id=self.institution, room=self.room2, bed_code="A")

        # 2. Users & Profiles
        self.student1 = User.objects.create_user(
            username="student_ui_1",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311701"
        )
        StudentProfile.objects.create(user=self.student1, institution_id=self.institution, gender="M")

        self.student2 = User.objects.create_user(
            username="student_ui_2",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311702"
        )
        StudentProfile.objects.create(user=self.student2, institution_id=self.institution, gender="M")

        self.warden = User.objects.create_user(
            username="warden_ui",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.HOSTEL_WARDEN,
            is_staff=True
        )
        WardenProfile.objects.create(user=self.warden, institution_id=self.institution, assigned_hostel=self.hostel_bh1)

        self.chief_warden = User.objects.create_user(
            username="chief_warden_ui",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.CHIEF_WARDEN,
            is_staff=True
        )
        WardenProfile.objects.create(user=self.chief_warden, institution_id=self.institution, assigned_hostel=None)

        self.admin = User.objects.create_user(
            username="admin_ui",
            password="Password@123",
            institution_id=self.institution,
            role=UserRole.HOSTEL_ADMIN,
            is_staff=True
        )

        # 3. Allocations (Passed cooling-off: 40 days ago)
        past_date = timezone.now() - timedelta(days=40)
        self.occ1 = BedOccupancy.objects.create(
            institution_id=self.institution,
            student=self.student1,
            bed=self.bed1,
            allocated_at=past_date,
            is_active=True
        )
        self.occ2 = BedOccupancy.objects.create(
            institution_id=self.institution,
            student=self.student2,
            bed=self.bed2,
            allocated_at=past_date,
            is_active=True
        )

        # 4. Policy Rule
        self.policy = PolicyRule.objects.create(
            institution_id=self.institution,
            cooling_off_days=30,
            proposal_ttl_hours=48,
            max_chain_length=5,
            is_active=True
        )

    def test_root_redirect_view(self):
        # Anonymous -> Login
        res = self.client.get("/")
        assert res.status_code == 302
        assert reverse("ui_login") in res.url

        # Student -> Student Dashboard
        self.client.force_login(self.student1)
        res = self.client.get("/")
        assert res.status_code == 302
        assert reverse("ui_student_dashboard") in res.url

        # Warden -> Warden Console
        self.client.force_login(self.warden)
        res = self.client.get("/")
        assert res.status_code == 302
        assert reverse("ui_warden_console") in res.url

        # Admin -> Analytics Portal
        self.client.force_login(self.admin)
        res = self.client.get("/")
        assert res.status_code == 302
        assert reverse("ui_admin_portal") in res.url

    def test_login_logout_views(self):
        # GET Login Page
        res = self.client.get(reverse("ui_login"))
        assert res.status_code == 200
        assert b"Sign In to Portal" in res.content
        assert b"Demo Persona Switcher" in res.content
        # WCAG Responsive viewport tag check
        assert b'name="viewport"' in res.content
        assert b"width=device-width" in res.content

        # POST Invalid Credentials
        res = self.client.post(reverse("ui_login"), {"username": "student_ui_1", "password": "WrongPassword"})
        assert res.status_code == 200
        assert b"Invalid username or password" in res.content

        # POST Valid Credentials
        res = self.client.post(reverse("ui_login"), {"username": "student_ui_1", "password": "Password@123"})
        assert res.status_code == 302
        assert reverse("ui_student_dashboard") in res.url

        # Quick Login Switcher
        res = self.client.get(reverse("ui_quick_login", kwargs={"username": "chief_warden_ui"}))
        assert res.status_code == 302
        assert reverse("ui_warden_console") in res.url

        # Logout
        res = self.client.get(reverse("ui_logout"))
        assert res.status_code == 302
        assert reverse("ui_login") in res.url

    def test_student_dashboard_view_rendering_and_actions(self):
        # 1. Unauthenticated -> 302 redirect
        res = self.client.get(reverse("ui_student_dashboard"))
        assert res.status_code == 302

        # 2. Authenticated Student Dashboard GET
        self.client.force_login(self.student1)
        res = self.client.get(reverse("ui_student_dashboard"))
        assert res.status_code == 200
        assert b"Boys Hostel 1" in res.content
        assert b"Room 101" in res.content
        assert b"Bed A" in res.content
        assert b"Eligible for Swap" in res.content
        assert b"Cooling-Off Period" in res.content

        # 3. Submit Exchange Request POST
        res = self.client.post(reverse("ui_student_dashboard"), {
            "action": "submit_request",
            "target_hostel_ids": [str(self.hostel_bh2.id)],
            "target_room_types": ["AC_1S"],
            "reason_category": "ACADEMIC",
            "notes": "Prefer closer to lecture hall"
        })
        assert res.status_code == 302
        req = ExchangeRequest.objects.filter(student=self.student1, status=ExchangeRequestStatus.OPEN).first()
        assert req is not None
        assert req.reason_category == "ACADEMIC"

        # Verify dashboard now shows active request
        res = self.client.get(reverse("ui_student_dashboard"))
        assert res.status_code == 200
        assert b"Withdraw Request" in res.content

        # 4. Withdraw Request POST
        res = self.client.post(reverse("ui_student_dashboard"), {
            "action": "withdraw_request",
            "request_id": str(req.id)
        })
        assert res.status_code == 302
        req.refresh_from_db()
        assert req.status == ExchangeRequestStatus.WITHDRAWN

    def test_student_proposal_voting_ui(self):
        # Setup active proposal with student1 and student2
        self.client.force_login(self.student1)
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.student1,
            current_bed=self.bed1,
            target_hostel_ids=[self.hostel_bh2.code],
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.student2,
            current_bed=self.bed2,
            target_hostel_ids=[self.hostel_bh1.code],
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        proposal = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.PENDING_ACCEPTANCE,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        part1 = ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=proposal,
            request=req1,
            student=self.student1,
            from_bed=self.bed1,
            to_bed=self.bed2,
            rotation_order=1,
            decision=ParticipantDecision.PENDING
        )
        part2 = ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=proposal,
            request=req2,
            student=self.student2,
            from_bed=self.bed2,
            to_bed=self.bed1,
            rotation_order=2,
            decision=ParticipantDecision.PENDING
        )

        # GET Dashboard shows Proposal card with Countdown Timer
        res = self.client.get(reverse("ui_student_dashboard"))
        assert res.status_code == 200
        assert b"2-Party Rotation Swap" in res.content
        assert b"Accept Swap Proposal" in res.content
        assert b"Decline Swap" in res.content

        # POST Accept Swap
        res = self.client.post(reverse("ui_student_dashboard"), {
            "action": "vote_proposal",
            "proposal_id": str(proposal.id),
            "decision": "ACCEPT"
        })
        assert res.status_code == 302
        part1.refresh_from_db()
        assert part1.decision == ParticipantDecision.ACCEPT

    def test_warden_console_and_cycle_visualizer(self):
        # 1. Student access -> 403 Forbidden
        self.client.force_login(self.student1)
        res = self.client.get(reverse("ui_warden_console"))
        assert res.status_code == 403

        # 2. Setup proposal ready for warden approval
        proposal = ExchangeProposal.objects.create(
            institution_id=self.institution,
            cycle_length=2,
            status=ProposalStatus.PENDING_WARDEN_APPROVAL,
            expires_at=timezone.now() + timedelta(hours=48)
        )
        req1 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.student1,
            current_bed=self.bed1,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        req2 = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.student2,
            current_bed=self.bed2,
            status=ExchangeRequestStatus.LOCKED_IN_PROPOSAL
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=proposal,
            request=req1,
            student=self.student1,
            from_bed=self.bed1,
            to_bed=self.bed2,
            rotation_order=1,
            decision=ParticipantDecision.ACCEPT
        )
        ProposalParticipant.objects.create(
            institution_id=self.institution,
            proposal=proposal,
            request=req2,
            student=self.student2,
            from_bed=self.bed2,
            to_bed=self.bed1,
            rotation_order=2,
            decision=ParticipantDecision.ACCEPT
        )

        # 3. Chief Warden GET Console (Cross-hostel proposal visible to Chief Warden)
        self.client.force_login(self.chief_warden)
        res = self.client.get(reverse("ui_warden_console"))
        assert res.status_code == 200
        assert b"Warden Approval Console" in res.content
        # Check SVG directed cycle elements rendered
        assert b"<svg" in res.content
        assert b"viewBox=\"0 0 360 320\"" in res.content
        assert b"marker id=\"arrow-" in res.content
        assert b"Approve & Execute Swap" in res.content

        # 4. POST Approval Action
        res = self.client.post(reverse("ui_warden_console"), {
            "action": "approval_action",
            "proposal_id": str(proposal.id),
            "decision": "APPROVE",
            "remarks": "Official Chief Warden Approval per Section 3.2.5."
        })
        assert res.status_code == 302
        proposal.refresh_from_db()
        assert proposal.status == ProposalStatus.EXECUTED

        # Verify bed occupancies swapped
        occ_s1 = BedOccupancy.objects.get(student=self.student1, is_active=True)
        occ_s2 = BedOccupancy.objects.get(student=self.student2, is_active=True)
        assert occ_s1.bed == self.bed2
        assert occ_s2.bed == self.bed1

    def test_admin_analytics_portal(self):
        # 1. Student access -> 403 Forbidden
        self.client.force_login(self.student1)
        res = self.client.get(reverse("ui_admin_portal"))
        assert res.status_code == 403

        # 2. Admin GET Portal
        self.client.force_login(self.admin)
        res = self.client.get(reverse("ui_admin_portal"))
        assert res.status_code == 200
        assert b"Executive Analytics" in res.content
        assert b"Total Requests" in res.content
        assert b"Completed Swaps" in res.content
        assert b"volumeChart" in res.content
        assert b"cycleChart" in res.content
        assert b"demandChart" in res.content
        assert b"Export P03 CSV" in res.content

        # 3. POST Update Policy Rules
        res = self.client.post(reverse("ui_admin_portal"), {
            "action": "update_policy",
            "cooling_off_days": 45,
            "proposal_ttl_hours": 36,
            "max_chain_length": 4
        })
        assert res.status_code == 302
        self.policy.refresh_from_db()
        assert self.policy.cooling_off_days == 45
        assert self.policy.proposal_ttl_hours == 36
        assert self.policy.max_chain_length == 4
