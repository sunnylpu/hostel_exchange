import pytest
from django.core.exceptions import PermissionDenied
from apps.accounts.models import User, UserRole
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy, GenderCategory
from apps.exchanges.models import ExchangeRequest, ExchangeRequestStatus
from apps.analytics.models import AuditEntry, AuditAction
from apps.analytics.services.audit_service import AuditLogger

@pytest.mark.django_db
class TestAuditTrail:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        self.institution = "LPU_MAIN"
        self.user = User.objects.create_user(
            username="audit_user",
            institution_id=self.institution,
            role=UserRole.STUDENT,
            registration_number="12311501"
        )
        self.hostel = Hostel.objects.create(
            institution_id=self.institution,
            name="Hostel Alpha",
            code="HA",
            gender_segregation=GenderCategory.MALE
        )
        self.block = Block.objects.create(institution_id=self.institution, hostel=self.hostel, name="Block A", code="A")
        self.room = Room.objects.create(institution_id=self.institution, block=self.block, room_number="101")
        self.bed = Bed.objects.create(institution_id=self.institution, room=self.room, bed_code="A")

        self.request_obj = ExchangeRequest.objects.create(
            institution_id=self.institution,
            student=self.user,
            current_bed=self.bed,
            status=ExchangeRequestStatus.OPEN
        )

    def test_audit_entry_creation(self):
        entry = AuditLogger.log_event(
            action=AuditAction.REQUEST_CREATED,
            actor=self.user,
            target_instance=self.request_obj,
            changes={"target_hostel": "HA"},
            client_ip="127.0.0.1"
        )
        assert entry.id is not None
        assert entry.action == AuditAction.REQUEST_CREATED
        assert entry.actor == self.user
        assert entry.target_model == "ExchangeRequest"
        assert entry.target_id == str(self.request_obj.id)
        assert entry.changes_payload == {"target_hostel": "HA"}
        assert entry.client_ip == "127.0.0.1"

    def test_audit_entry_strict_immutability(self):
        """FR-07 (3.2.7.5): Block UPDATE and DELETE operations on AuditEntry at ORM level."""
        entry = AuditLogger.log_event(
            action=AuditAction.REQUEST_CREATED,
            actor=self.user,
            target_instance=self.request_obj
        )

        # Attempt to modify existing audit record
        entry.action = AuditAction.SWAP_EXECUTED
        with pytest.raises(PermissionDenied) as exc:
            entry.save()
        assert "immutable" in str(exc.value).lower()

        # Attempt to delete audit record
        with pytest.raises(PermissionDenied) as exc:
            entry.delete()
        assert "cannot be deleted" in str(exc.value).lower()

    def test_dpdp_act_pii_sanitization(self):
        """FR-07 / 3.5.4: Enforces zero student PII in logs (passwords, phone numbers, tokens redacted)."""
        dirty_payload = {
            "action_note": "Request submitted",
            "password": "SecretPassword123",
            "phone_number": "+919876543210",
            "auth_token": "bearer-token-xyz",
            "user_email": "student@lpu.in",
            "safe_metadata": {"cycle_length": 3}
        }
        sanitized = AuditLogger.sanitize_payload(dirty_payload)

        assert sanitized["password"] == "[REDACTED_DPDP_COMPLIANT]"
        assert sanitized["phone_number"] == "[REDACTED_DPDP_COMPLIANT]"
        assert sanitized["auth_token"] == "[REDACTED_DPDP_COMPLIANT]"
        assert sanitized["user_email"] == "[REDACTED_DPDP_COMPLIANT]"
        assert sanitized["action_note"] == "Request submitted"
        assert sanitized["safe_metadata"]["cycle_length"] == 3
