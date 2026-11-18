from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db import models
from apps.accounts.models import UserRole
from apps.inventory.models import BedOccupancy, Hostel, RoomCategory
from apps.exchanges.models import (
    ExchangeRequest,
    ExchangeRequestStatus,
    ExchangeProposal,
    ProposalStatus,
    ParticipantDecision,
    ReasonCategory
)
from apps.exchanges.services.request_service import RequestLifecycleService
from apps.exchanges.services.proposal_service import ProposalConsentService
from apps.policy.services import PolicyEngine
from apps.integrations.erp_client import ERPClient
from apps.transfers.models import TransferRecord
from apps.core.exceptions import P04BaseException

@login_required(login_url="ui_login")
def student_dashboard_view(request):
    """
    Main student exchange dashboard (Module M1/M4, FR-01/FR-04).
    Renders assigned bed card, live eligibility status, active request builder,
    status progress tracker, and live countdown proposal modal.
    """
    student = request.user

    # Handle POST Actions
    if request.method == "POST":
        action = request.POST.get("action")
        
        if action == "submit_request":
            target_hostel_ids = request.POST.getlist("target_hostel_ids")
            target_room_types = request.POST.getlist("target_room_types")
            reason_category = request.POST.get("reason_category", ReasonCategory.PERSONAL)
            notes = request.POST.get("notes", "").strip()

            try:
                req = RequestLifecycleService.create_request(
                    student=student,
                    target_hostel_ids=target_hostel_ids,
                    target_room_types=target_room_types,
                    reason_category=reason_category,
                    notes=notes,
                )
                messages.success(request, f"Exchange request #{str(req.id)[:8]} submitted to matching pool!")
            except P04BaseException as exc:
                messages.error(request, f"Submission error: {str(exc)}")
            except Exception as exc:
                messages.error(request, f"Unexpected error: {str(exc)}")
            return redirect("ui_student_dashboard")

        elif action == "withdraw_request":
            request_id = request.POST.get("request_id")
            try:
                RequestLifecycleService.withdraw_request(request_id=request_id, student=student)
                messages.success(request, "Your exchange request has been withdrawn.")
            except P04BaseException as exc:
                messages.error(request, f"Withdrawal error: {str(exc)}")
            except Exception as exc:
                messages.error(request, f"Unexpected error: {str(exc)}")
            return redirect("ui_student_dashboard")

        elif action == "vote_proposal":
            proposal_id = request.POST.get("proposal_id")
            decision = request.POST.get("decision", "").strip().upper()
            try:
                ProposalConsentService.record_decision(
                    proposal_id=proposal_id,
                    student=student,
                    decision=decision
                )
                if decision == ParticipantDecision.ACCEPT:
                    messages.success(request, "You accepted the swap proposal! Awaiting consensus & warden approval.")
                else:
                    messages.info(request, "You declined the swap proposal. Per institutional rules, your request was withdrawn.")
            except P04BaseException as exc:
                messages.error(request, f"Voting error: {str(exc)}")
            except Exception as exc:
                messages.error(request, f"Unexpected error: {str(exc)}")
            return redirect("ui_student_dashboard")

    # Current Bed Occupancy
    current_occupancy = BedOccupancy.objects.filter(
        student=student,
        is_active=True
    ).select_related("bed__room__block__hostel").first()

    # Roommates in the same room
    roommates = []
    if current_occupancy:
        roommates = BedOccupancy.objects.filter(
            bed__room=current_occupancy.bed.room,
            is_active=True
        ).exclude(student=student).select_related("student", "bed")

    # Live Eligibility Check
    policy = PolicyEngine.get_active_policy(student.institution_id)
    cooling_off_passed = False
    cooling_off_days_remaining = 0
    days_allocated = 0

    if current_occupancy:
        days_allocated = (timezone.now() - current_occupancy.allocated_at).days
        cooling_off_passed = days_allocated >= policy.cooling_off_days
        cooling_off_days_remaining = max(0, policy.cooling_off_days - days_allocated)

    fee_cleared = False
    disciplinary_hold = False
    erp_error = None
    try:
        erp_res = ERPClient.check_holds(
            student_id=str(student.id),
            registration_number=student.registration_number
        )
        fee_cleared = erp_res.fee_cleared
        disciplinary_hold = erp_res.disciplinary_hold
    except Exception as exc:
        erp_error = str(exc)

    is_overall_eligible = (
        current_occupancy is not None
        and cooling_off_passed
        and fee_cleared
        and not disciplinary_hold
        and erp_error is None
    )

    # Active Request
    active_request = RequestLifecycleService.get_active_request(student)

    # Active Proposal
    active_proposal = ExchangeProposal.objects.filter(
        participants__student=student
    ).exclude(
        status__in=[
            ProposalStatus.REJECTED_BY_PARTICIPANT,
            ProposalStatus.REJECTED_BY_AUTHORITY,
            ProposalStatus.EXPIRED,
            ProposalStatus.INVALIDATED_CONFLICT
        ]
    ).order_by("-created_at").first()

    my_participant = None
    all_participants = []
    expires_in_seconds = 0
    if active_proposal:
        my_participant = active_proposal.participants.filter(student=student).select_related(
            "from_bed__room__block__hostel", "to_bed__room__block__hostel"
        ).first()
        all_participants = list(active_proposal.participants.select_related(
            "student", "from_bed__room__block__hostel", "to_bed__room__block__hostel"
        ).order_by("rotation_order"))
        if not active_proposal.is_expired:
            delta = active_proposal.expires_at - timezone.now()
            expires_in_seconds = max(0, int(delta.total_seconds()))

    # Past Transfer Records
    transfer_records = TransferRecord.objects.filter(
        student=student
    ).select_related(
        "old_bed__room__block__hostel", "new_bed__room__block__hostel", "proposal"
    ).order_by("-transferred_at")

    # Available Hostels and Categories for Request Form
    student_gender = getattr(getattr(student, "student_profile", None), "gender", "M")
    available_hostels = Hostel.objects.filter(
        institution_id=student.institution_id
    ).filter(
        models.Q(gender_segregation=student_gender) | models.Q(gender_segregation="COED")
    )
    room_categories = RoomCategory.choices
    reason_categories = ReasonCategory.choices

    context = {
        "student": student,
        "current_occupancy": current_occupancy,
        "roommates": roommates,
        "policy": policy,
        "cooling_off_passed": cooling_off_passed,
        "cooling_off_days_remaining": cooling_off_days_remaining,
        "days_allocated": days_allocated,
        "fee_cleared": fee_cleared,
        "disciplinary_hold": disciplinary_hold,
        "erp_error": erp_error,
        "is_overall_eligible": is_overall_eligible,
        "active_request": active_request,
        "active_proposal": active_proposal,
        "my_participant": my_participant,
        "all_participants": all_participants,
        "expires_in_seconds": expires_in_seconds,
        "transfer_records": transfer_records,
        "available_hostels": available_hostels,
        "room_categories": room_categories,
        "reason_categories": reason_categories,
    }

    return render(request, "dashboard/index.html", context)
