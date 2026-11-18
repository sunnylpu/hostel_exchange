import pytest
from datetime import timedelta
from django.utils import timezone
from django.test import Client
from django.urls import reverse
from apps.accounts.models import User, UserRole
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory, RoomCategory
from apps.exchanges.models import (
    ExchangeRequest,
    ExchangeRequestStatus,
    ExchangeProposal,
    ProposalStatus
)
from apps.approvals.models import ApprovalRecord, ApprovalDecision
from apps.analytics.models import AuditEntry, AuditAction
from apps.analytics.services.analytics_service import OperationalAnalyticsService

@pytest.mark.django_db
class TestOperationalAnalytics:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.institution = "LPU_MAIN"
        self.hostel1 = Hostel.objects.create(institution_id=self.institution, name="Boys Hostel 1", code="BH-1", gender_segregation=GenderCategory.MALE)
        self.hostel2 = Hostel.objects.create(institution_id=self.institution, name="Boys Hostel 2", code="BH-2", gender_segregation=GenderCategory.MALE)
        self.block = Block.objects.create(institution_id=self.institution, hostel=self.hostel1, name="Block A", code="A")
        self.room = Room.objects.create(institution_id=self.institution, block=self.block, room_number="101")
        self.bed = Bed.objects.create(institution_id=self.institution, room=self.room, bed_code="A")

        # Staff
        self.admin = User.objects.create_user(username="admin_analytics", institution_id=self.institution, role=UserRole.HOSTEL_ADMIN, is_staff=True)
        self.dean = User.objects.create_user(username="dean_analytics", institution_id=self.institution, role=UserRole.DEAN_SW)
        self.student = User.objects.create_user(username="student_analytics", institution_id=self.institution, role=UserRole.STUDENT, registration_number="12311601")

        # Requests in various states
        ExchangeRequest.objects.create(institution_id=self.institution, student=self.student, current_bed=self.bed, target_hostel_ids=["BH-2"], target_room_types=["AC_1S"], reason_category="ACADEMIC", status=ExchangeRequestStatus.COMPLETED)
        ExchangeRequest.objects.create(institution_id=self.institution, student=self.student, current_bed=self.bed, target_hostel_ids=["BH-2"], target_room_types=["AC_1S"], reason_category="MEDICAL", status=ExchangeRequestStatus.OPEN)
        ExchangeRequest.objects.create(institution_id=self.institution, student=self.student, current_bed=self.bed, target_hostel_ids=["BH-1"], reason_category="PERSONAL", status=ExchangeRequestStatus.WITHDRAWN)

        # Proposals
        p2 = ExchangeProposal.objects.create(institution_id=self.institution, cycle_length=2, status=ProposalStatus.EXECUTED, expires_at=timezone.now() + timedelta(hours=48))
        p3 = ExchangeProposal.objects.create(institution_id=self.institution, cycle_length=3, status=ProposalStatus.PENDING_WARDEN_APPROVAL, expires_at=timezone.now() + timedelta(hours=48))

        # Approval Record for SLA test
        ApprovalRecord.objects.create(
            institution_id=self.institution,
            proposal=p2,
            approver=self.admin,
            decision=ApprovalDecision.APPROVE,
            remarks="Approved immediately"
        )

    def test_kpi_overview_calculations(self):
        kpi = OperationalAnalyticsService.get_kpi_overview(self.institution)
        assert kpi["requests"]["total"] == 3
        assert kpi["requests"]["completed"] == 1
        assert kpi["requests"]["open"] == 1
        assert kpi["requests"]["withdrawn"] == 1
        assert kpi["requests"]["success_rate_percent"] == 33.3
        assert kpi["proposals"]["total"] == 2
        assert kpi["proposals"]["executed"] == 1
        assert kpi["proposals"]["execution_rate_percent"] == 50.0

    def test_cycle_distribution(self):
        dist = OperationalAnalyticsService.get_cycle_distribution(self.institution)
        assert dist["total_cycles_detected"] == 2
        counts = {d["cycle_length"]: d["count"] for d in dist["distribution"]}
        assert counts[2] == 1
        assert counts[3] == 1
        assert counts[4] == 0
        assert counts[5] == 0

    def test_warden_turnaround_sla(self):
        sla = OperationalAnalyticsService.get_warden_turnaround_sla(self.institution)
        assert sla["total_reviews_conducted"] == 1
        assert sla["average_turnaround_hours"] >= 0.0
        assert sla["sla_compliance_rate_percent"] == 100.0

    def test_demand_heatmap(self):
        heatmap = OperationalAnalyticsService.get_demand_heatmap(self.institution)
        hostel_demands = {h["hostel_identifier"]: h["demand_count"] for h in heatmap["top_requested_hostels"]}
        assert hostel_demands.get("BH-2") == 2
        assert hostel_demands.get("BH-1") == 1

        cat_demands = {c["room_category"]: c["demand_count"] for c in heatmap["top_requested_room_categories"]}
        assert cat_demands.get("AC_1S") == 2

    def test_p03_demand_data_export_json_and_csv(self):
        # JSON export
        json_export = OperationalAnalyticsService.export_p03_demand_data(self.institution, format_type="json")
        assert json_export["source_project"] == "P04_HOSTEL_EXCHANGE"
        assert json_export["target_project"] == "P03_ALLOCATION_AND_MATCHING"
        assert "demand_matrix" in json_export

        # CSV export
        csv_export = OperationalAnalyticsService.export_p03_demand_data(self.institution, format_type="csv")
        assert "Category,Item,Demand Count" in csv_export
        assert "Hostel,BH-2,2" in csv_export

    def test_rest_api_analytics_endpoints_and_rbac(self):
        client = Client()

        # 1. Student access blocked: 403 Forbidden
        client.force_login(self.student)
        overview_url = reverse("analytics_overview")
        resp_student = client.get(overview_url)
        assert resp_student.status_code == 403

        # 2. Dean access permitted: 200 OK
        client.force_login(self.dean)
        resp_dean = client.get(overview_url)
        assert resp_dean.status_code == 200
        assert "requests" in resp_dean.json()

        # 3. Cycle distribution endpoint
        cycles_url = reverse("analytics_cycles")
        resp_cycles = client.get(cycles_url)
        assert resp_cycles.status_code == 200
        assert resp_cycles.json()["total_cycles_detected"] == 2

        # 4. P03 CSV Export endpoint
        export_url = reverse("analytics_export_p03")
        resp_export = client.get(export_url, {"export_format": "csv"})
        assert resp_export.status_code == 200
        assert resp_export["Content-Type"] == "text/csv"
        assert "P04_Demand_Feedback_P03.csv" in resp_export["Content-Disposition"]

        # 5. Audit logs endpoint
        audit_url = reverse("analytics_audit_logs")
        resp_audit = client.get(audit_url)
        assert resp_audit.status_code == 200
        assert isinstance(resp_audit.json(), list)
