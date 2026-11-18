from typing import Optional, List
from django.db import transaction
from apps.accounts.models import User
from apps.inventory.models import BedOccupancy, Room
from apps.inventory.adapters import P03InventoryAdapter
from apps.policy.services import PolicyEngine
from apps.exchanges.models import ExchangeRequest, ExchangeRequestStatus, ReasonCategory
from apps.analytics.services.audit_service import AuditLogger
from apps.analytics.models import AuditAction
from apps.core.exceptions import (
    P04BaseException,
    ActiveRequestConflictException,
    PolicyViolationException,
    RequestLockedException
)

class RequestLifecycleService:
    """
    Implements Module M1 / FR-01: Exchange Request Creation & Lifecycle Management.
    Enforces authentication, P03 bed verification, single-active-request invariants,
    and policy evaluation before persisting.
    """

    @classmethod
    def create_request(
        cls,
        student: User,
        target_hostel_ids: Optional[List[str]] = None,
        target_room_types: Optional[List[str]] = None,
        specific_target_room_id: Optional[str] = None,
        reason_category: str = ReasonCategory.PERSONAL,
        notes: str = "",
    ) -> ExchangeRequest:
        # Step 1: Verify student holds an active bed in P03
        current_occ = P03InventoryAdapter.get_student_active_occupancy(student)
        if not current_occ or not current_occ.is_active:
            raise P04BaseException("Student does not hold an active bed allocation in P03.")

        # Step 2: Enforce single-active-request invariant
        active_exists = ExchangeRequest.objects.filter(
            institution_id=student.institution_id,
            student=student,
            status__in=[ExchangeRequestStatus.OPEN, ExchangeRequestStatus.LOCKED_IN_PROPOSAL]
        ).exists()
        if active_exists:
            raise ActiveRequestConflictException(
                "An active exchange request is already open or locked in an active proposal for this student."
            )

        # Step 3: Specific target room lookup if provided
        specific_room = None
        if specific_target_room_id:
            specific_room = Room.objects.filter(
                id=specific_target_room_id,
                institution_id=student.institution_id
            ).first()

        # Step 4: Invoke Policy Validation (FR-02)
        policy_result = PolicyEngine.validate_request_eligibility(
            student=student,
            current_occupancy=current_occ,
            target_hostel_ids=target_hostel_ids,
            target_room_types=target_room_types
        )
        if not policy_result.is_eligible:
            raise PolicyViolationException(
                "Exchange request does not satisfy institutional eligibility policies.",
                reasons=policy_result.reasons
            )

        # Step 5: Persist request with status = OPEN
        request_obj = ExchangeRequest.objects.create(
            institution_id=student.institution_id,
            student=student,
            current_bed=current_occ.bed,
            target_hostel_ids=target_hostel_ids or [],
            target_room_types=target_room_types or [],
            specific_target_room=specific_room,
            reason_category=reason_category,
            notes=notes,
            status=ExchangeRequestStatus.OPEN
        )

        AuditLogger.log_event(
            action=AuditAction.REQUEST_CREATED,
            actor=student,
            target_instance=request_obj,
            changes={"target_hostel_ids": target_hostel_ids, "target_room_types": target_room_types, "reason": reason_category}
        )

        return request_obj

    @classmethod
    def update_request(
        cls,
        request_id: str,
        student: User,
        target_hostel_ids: Optional[List[str]] = None,
        target_room_types: Optional[List[str]] = None,
        specific_target_room_id: Optional[str] = None,
        reason_category: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> ExchangeRequest:
        req = ExchangeRequest.objects.filter(id=request_id, student=student).first()
        if not req:
            raise P04BaseException("Exchange request not found.")

        # Modifications permitted only while status == OPEN
        if req.status == ExchangeRequestStatus.LOCKED_IN_PROPOSAL:
            raise RequestLockedException(
                "Cannot modify request: This request is currently locked in an active swap proposal."
            )
        if req.status != ExchangeRequestStatus.OPEN:
            raise P04BaseException(f"Cannot modify request with terminal status: {req.status}.")

        current_occ = P03InventoryAdapter.get_student_active_occupancy(student)
        if not current_occ:
            raise P04BaseException("Current bed occupancy missing.")

        new_hostel_ids = target_hostel_ids if target_hostel_ids is not None else req.target_hostel_ids
        new_room_types = target_room_types if target_room_types is not None else req.target_room_types

        # Re-validate policy if target preferences changed
        policy_result = PolicyEngine.validate_request_eligibility(
            student=student,
            current_occupancy=current_occ,
            target_hostel_ids=new_hostel_ids,
            target_room_types=new_room_types
        )
        if not policy_result.is_eligible:
            raise PolicyViolationException(
                "Updated criteria fail institutional eligibility policies.",
                reasons=policy_result.reasons
            )

        if target_hostel_ids is not None:
            req.target_hostel_ids = target_hostel_ids
        if target_room_types is not None:
            req.target_room_types = target_room_types
        if specific_target_room_id is not None:
            req.specific_target_room = Room.objects.filter(
                id=specific_target_room_id,
                institution_id=student.institution_id
            ).first()
        if reason_category is not None:
            req.reason_category = reason_category
        if notes is not None:
            req.notes = notes

        req.save()

        AuditLogger.log_event(
            action=AuditAction.REQUEST_MODIFIED,
            actor=student,
            target_instance=req,
            changes={"notes": notes, "target_room_types": req.target_room_types}
        )

        return req

    @classmethod
    def withdraw_request(cls, request_id: str, student: User) -> ExchangeRequest:
        req = ExchangeRequest.objects.filter(id=request_id, student=student).first()
        if not req:
            raise P04BaseException("Exchange request not found.")

        if req.status == ExchangeRequestStatus.LOCKED_IN_PROPOSAL:
            raise RequestLockedException(
                "Cannot withdraw request: This request is currently locked in an active proposal."
            )
        if req.status != ExchangeRequestStatus.OPEN:
            raise P04BaseException(f"Cannot withdraw request in status: {req.status}.")

        req.status = ExchangeRequestStatus.WITHDRAWN
        req.save()

        AuditLogger.log_event(
            action=AuditAction.REQUEST_WITHDRAWN,
            actor=student,
            target_instance=req
        )

        return req

    @classmethod
    def get_active_request(cls, student: User) -> Optional[ExchangeRequest]:
        return ExchangeRequest.objects.filter(
            student=student,
            status__in=[ExchangeRequestStatus.OPEN, ExchangeRequestStatus.LOCKED_IN_PROPOSAL]
        ).select_related(
            "current_bed", "current_bed__room", "current_bed__room__block", "current_bed__room__block__hostel",
            "specific_target_room"
        ).first()
