import pytest
from apps.integrations.erp_client import ERPClient, ERPHoldStatus
from apps.core.exceptions import ERPServiceUnavailableException

class TestERPAdapter:
    def test_normal_clearance(self):
        status = ERPClient.check_holds(student_id="uuid-1", registration_number="12311029")
        assert isinstance(status, ERPHoldStatus)
        assert status.fee_cleared is True
        assert status.disciplinary_hold is False
        assert status.has_active_hold is False

    def test_fee_dues_hold(self):
        status = ERPClient.check_holds(student_id="uuid-fee", registration_number="123118881")
        assert status.fee_cleared is False
        assert status.disciplinary_hold is False
        assert status.has_active_hold is True
        assert "dues" in status.remarks.lower()

    def test_disciplinary_inquiry_hold(self):
        status = ERPClient.check_holds(student_id="uuid-disc", registration_number="123119991")
        assert status.fee_cleared is True
        assert status.disciplinary_hold is True
        assert status.has_active_hold is True
        assert "proctor" in status.remarks.lower()

    def test_erp_fail_closed_on_service_unavailable(self):
        """FR-02: Fail closed. If ERP times out or fails, verification blocks progress with error."""
        with pytest.raises(ERPServiceUnavailableException) as excinfo:
            ERPClient.check_holds(student_id="uuid-outage", registration_number="123117770")
        assert "gateway timeout" in str(excinfo.value)
