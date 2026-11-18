from dataclasses import dataclass, field
from typing import List, Optional
from django.utils import timezone
from apps.inventory.models import BedOccupancy, Hostel
from apps.policy.models import PolicyRule
from apps.integrations.erp_client import ERPClient
from apps.core.exceptions import ERPServiceUnavailableException

@dataclass
class PolicyValidationResult:
    is_eligible: bool
    reasons: List[str] = field(default_factory=list)

class PolicyEngine:
    """
    Validates exchange requests against institutional rules (FR-02 / Module M2).
    Evaluated at request submission and re-evaluated prior to final swap execution.
    """

    @classmethod
    def get_active_policy(cls, institution_id: str) -> PolicyRule:
        policy = PolicyRule.objects.filter(institution_id=institution_id, is_active=True).first()
        if not policy:
            policy = PolicyRule.objects.create(institution_id=institution_id)
        return policy

    @classmethod
    def validate_request_eligibility(
        cls,
        student,
        current_occupancy: BedOccupancy,
        target_hostel_ids: Optional[List[str]] = None,
        target_room_types: Optional[List[str]] = None,
    ) -> PolicyValidationResult:
        policy = cls.get_active_policy(student.institution_id)
        violations = []

        # 1. Cooling-Off Period Evaluation
        elapsed_days = (timezone.now() - current_occupancy.allocated_at).days
        if elapsed_days < policy.cooling_off_days:
            remaining = policy.cooling_off_days - elapsed_days
            violations.append(
                f"Cooling-off policy active: You must wait {remaining} more day(s) before applying for an exchange "
                f"(allocated on {current_occupancy.allocated_at.strftime('%Y-%m-%d')}, required: {policy.cooling_off_days} days)."
            )

        # 2. ERP/SIS Clearance Validation (Fail-Closed)
        try:
            erp_status = ERPClient.check_holds(
                student_id=str(student.id),
                registration_number=student.registration_number
            )
            if not erp_status.fee_cleared:
                violations.append(f"Fee clearance hold: {erp_status.remarks or 'Pending dues'}.")
            if erp_status.disciplinary_hold:
                violations.append(f"Disciplinary hold: {erp_status.remarks or 'Active proctorial hold'}.")
        except ERPServiceUnavailableException as exc:
            # Enforce Fail-Closed rule per FR-02 (3.2.2.5)
            violations.append(f"Eligibility verification blocked: {str(exc)}")

        # 3. Gender and Hostel Block Segregation
        if target_hostel_ids:
            student_gender = getattr(getattr(student, "student_profile", None), "gender", "M")
            for h_id in target_hostel_ids:
                hostel = Hostel.objects.filter(id=h_id).first()
                if hostel and hostel.gender_segregation != student_gender and hostel.gender_segregation != "COED":
                    violations.append(
                        f"Gender segregation rule: Target hostel '{hostel.name}' is designated for "
                        f"{hostel.get_gender_segregation_display()} residents only."
                    )

        return PolicyValidationResult(
            is_eligible=(len(violations) == 0),
            reasons=violations
        )
