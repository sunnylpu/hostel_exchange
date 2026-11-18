from typing import Tuple, List, Optional
from django.db import transaction
from django.utils import timezone
from apps.accounts.models import User, UserRole
from apps.inventory.models import Hostel
from apps.exchanges.models import (
    ExchangeProposal,
    ProposalStatus,
    ExchangeRequestStatus
)
from apps.approvals.models import ApprovalRecord, ApprovalDecision
from apps.analytics.services.audit_service import AuditLogger
from apps.analytics.models import AuditAction
from apps.integrations.erp_client import ERPClient
from apps.core.exceptions import (
    P04BaseException,
    UnauthorizedParticipantException,
    PolicyViolationException
)

class ApprovalRoutingService:
    """
    Implements Module M5 / FR-05: Warden & Chief Warden Approval Workflow.
    Enforces object-level hostel scoping, intra- vs cross-hostel routing rules,
    mandatory written remarks, and real-time pre-approval ERP hold re-verification.
    """

    @classmethod
    def determine_required_authority(cls, proposal: ExchangeProposal) -> Tuple[bool, Optional[Hostel]]:
        """
        Determines whether a proposal is cross-hostel or intra-hostel.
        Returns: (is_cross_hostel: bool, single_hostel: Optional[Hostel])
        """
        participants = proposal.participants.select_related("from_bed__room__block__hostel").all()
        hostels = {p.from_bed.room.block.hostel for p in participants}

        if len(hostels) > 1:
            return True, None
        elif len(hostels) == 1:
            return False, list(hostels)[0]
        else:
            return False, None

    @classmethod
    def can_user_act_on_proposal(cls, user: User, proposal: ExchangeProposal) -> Tuple[bool, str]:
        """
        Verifies if the given user is authorized to approve/reject this proposal.
        """
        if user.is_superuser or user.role == UserRole.CHIEF_WARDEN:
            return True, "Chief Warden / Campus Authority"

        is_cross_hostel, single_hostel = cls.determine_required_authority(proposal)

        if is_cross_hostel:
            return False, "Cross-hostel rotations require campus-wide authorization by Chief Warden."

        if user.role == UserRole.HOSTEL_WARDEN:
            warden_profile = getattr(user, "warden_profile", None)
            assigned_hostel = warden_profile.assigned_hostel if warden_profile else None

            if not assigned_hostel:
                return False, "Warden profile has no assigned hostel."

            if single_hostel and assigned_hostel.id != single_hostel.id:
                return False, (
                    f"Warden is assigned to '{assigned_hostel.name}' and cannot act on "
                    f"transfers within '{single_hostel.name}'."
                )

            return True, "Assigned Hostel Warden Authority"

        return False, "User role does not possess residential warden review authority."

    @classmethod
    def get_pending_approvals_for_user(cls, user: User) -> List[ExchangeProposal]:
        """
        Retrieves the queue of proposals pending warden review scoped by the user's role.
        """
        base_qs = ExchangeProposal.objects.filter(
            institution_id=user.institution_id,
            status=ProposalStatus.PENDING_WARDEN_APPROVAL
        ).prefetch_related(
            "participants",
            "participants__student",
            "participants__from_bed__room__block__hostel",
            "participants__to_bed__room__block__hostel"
        ).order_by("-score", "created_at")

        if user.is_superuser or user.role in [UserRole.CHIEF_WARDEN, UserRole.HOSTEL_ADMIN, UserRole.DEAN_SW]:
            return list(base_qs)

        if user.role == UserRole.HOSTEL_WARDEN:
            warden_profile = getattr(user, "warden_profile", None)
            assigned_hostel = warden_profile.assigned_hostel if warden_profile else None
            if not assigned_hostel:
                return []

            scoped_proposals = []
            for proposal in base_qs:
                is_cross, single_hostel = cls.determine_required_authority(proposal)
                if not is_cross and single_hostel and single_hostel.id == assigned_hostel.id:
                    scoped_proposals.append(proposal)
            return scoped_proposals

        return []

    @classmethod
    def process_approval_action(
        cls,
        proposal_id: str,
        approver: User,
        decision: str,
        remarks: str
    ) -> Tuple[ExchangeProposal, ApprovalRecord]:
        clean_decision = decision.upper().strip()
        if clean_decision not in [ApprovalDecision.APPROVE, ApprovalDecision.REJECT]:
            raise P04BaseException(f"Invalid approval decision '{decision}'. Must be 'APPROVE' or 'REJECT'.")

        clean_remarks = (remarks or "").strip()
        if len(clean_remarks) < 5:
            raise P04BaseException("Mandatory written remarks justifying the administrative decision are required (min 5 characters).")

        proposal = ExchangeProposal.objects.filter(id=proposal_id).first()
        if not proposal:
            raise P04BaseException("Exchange proposal not found.")

        if proposal.status != ProposalStatus.PENDING_WARDEN_APPROVAL:
            raise P04BaseException(
                f"Proposal is not pending warden approval (Current status: {proposal.status})."
            )

        # Check authorization
        can_act, reason = cls.can_user_act_on_proposal(approver, proposal)
        if not can_act:
            raise UnauthorizedParticipantException(f"Forbidden: {reason}")

        is_cross_hostel, _ = cls.determine_required_authority(proposal)

        with transaction.atomic():
            if clean_decision == ApprovalDecision.REJECT:
                # 1. Update proposal status
                proposal.status = ProposalStatus.REJECTED_BY_AUTHORITY
                proposal.save(update_fields=["status", "updated_at"])

                # 2. Unlock all participants' requests back to OPEN
                for p in proposal.participants.select_related("request"):
                    p.request.status = ExchangeRequestStatus.OPEN
                    p.request.save(update_fields=["status", "updated_at"])

                # 3. Create immutable approval record
                record = ApprovalRecord.objects.create(
                    institution_id=approver.institution_id,
                    proposal=proposal,
                    approver=approver,
                    decision=ApprovalDecision.REJECT,
                    remarks=clean_remarks,
                    is_cross_hostel=is_cross_hostel
                )

                AuditLogger.log_event(
                    action=AuditAction.WARDEN_REJECTED,
                    actor=approver,
                    target_instance=proposal,
                    changes={"remarks": clean_remarks, "is_cross_hostel": is_cross_hostel}
                )

                return proposal, record

            elif clean_decision == ApprovalDecision.APPROVE:
                # Pre-approval ERP hold re-validation across all participants (FR-05 / 3.2.5.3)
                for p in proposal.participants.select_related("student"):
                    student = p.student
                    erp_status = ERPClient.check_holds(
                        student_id=str(student.id),
                        registration_number=student.registration_number
                    )
                    if not erp_status.fee_cleared:
                        raise PolicyViolationException(
                            f"Pre-approval fee clearance failed for participant {student.username}: {erp_status.remarks or 'Pending dues'}."
                        )
                    if erp_status.disciplinary_hold:
                        raise PolicyViolationException(
                            f"Pre-approval disciplinary hold active for participant {student.username}: {erp_status.remarks or 'Active disciplinary record'}."
                        )

                # 1. Update proposal status to APPROVED
                proposal.status = ProposalStatus.APPROVED
                proposal.save(update_fields=["status", "updated_at"])

                # 2. Create immutable approval record
                record = ApprovalRecord.objects.create(
                    institution_id=approver.institution_id,
                    proposal=proposal,
                    approver=approver,
                    decision=ApprovalDecision.APPROVE,
                    remarks=clean_remarks,
                    is_cross_hostel=is_cross_hostel
                )

                AuditLogger.log_event(
                    action=AuditAction.WARDEN_APPROVED,
                    actor=approver,
                    target_instance=proposal,
                    changes={"remarks": clean_remarks, "is_cross_hostel": is_cross_hostel}
                )

                return proposal, record
