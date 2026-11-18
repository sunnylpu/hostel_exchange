import math
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from apps.accounts.models import UserRole
from apps.approvals.models import ApprovalRecord, ApprovalDecision
from apps.approvals.services.approval_service import ApprovalRoutingService
from apps.transfers.services.atomic_swap_service import AtomicSwapExecutor
from apps.core.exceptions import P04BaseException

@login_required(login_url="ui_login")
def warden_console_view(request):
    """
    Warden & Chief Warden Approval Console (Module M5 / FR-05).
    Features object-level scoped proposal queue, interactive SVG directed cycle visualizer,
    and administrative decision workflow with mandatory remarks.
    """
    approver = request.user
    allowed_roles = [
        UserRole.HOSTEL_WARDEN,
        UserRole.CHIEF_WARDEN,
        UserRole.HOSTEL_ADMIN,
        UserRole.DEAN_SW
    ]
    if approver.role not in allowed_roles and not approver.is_staff and not approver.is_superuser:
        raise PermissionDenied("Access restricted to Hostel Wardens, Chief Warden, and Administrators.")

    # Handle POST Actions
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "approval_action":
            proposal_id = request.POST.get("proposal_id")
            decision = request.POST.get("decision", "").strip().upper()
            remarks = request.POST.get("remarks", "").strip()

            try:
                proposal, rec = ApprovalRoutingService.process_approval_action(
                    proposal_id=proposal_id,
                    approver=approver,
                    decision=decision,
                    remarks=remarks
                )
                if decision == ApprovalDecision.APPROVE:
                    AtomicSwapExecutor.execute_swap(proposal_id=str(proposal.id), auto_dispatch_pdf=False)
                    messages.success(
                        request,
                        f"Proposal #{str(proposal.id)[:8]} approved! Atomic bed swap executed successfully across {proposal.cycle_length} participants."
                    )
                else:
                    messages.info(
                        request,
                        f"Proposal #{str(proposal.id)[:8]} rejected. Participants' requests safely restored to OPEN pool."
                    )
            except P04BaseException as exc:
                messages.error(request, f"Approval action error: {str(exc)}")
            except Exception as exc:
                messages.error(request, f"Unexpected error during processing: {str(exc)}")
            return redirect("ui_warden_console")

    # Fetch Scoped Pending Proposals
    scoped_proposals = ApprovalRoutingService.get_pending_approvals_for_user(approver)

    # Compute SVG directed graph coordinates for each proposal
    for proposal in scoped_proposals:
        is_cross, single_hostel = ApprovalRoutingService.determine_required_authority(proposal)
        proposal.is_cross_hostel = is_cross
        proposal.single_hostel = single_hostel

        participants = list(proposal.participants.all().order_by("rotation_order"))
        k = len(participants)
        cx, cy, R = 180, 150, 90
        nodes = []
        for idx, pt in enumerate(participants):
            angle = -math.pi / 2 + (2 * math.pi * idx / k)
            nx = cx + R * math.cos(angle)
            ny = cy + R * math.sin(angle)
            nodes.append({
                "student": pt.student.username,
                "reg_no": pt.student.registration_number or "N/A",
                "from_room": f"{pt.from_bed.room.block.hostel.code} R-{pt.from_bed.room.room_number} Bed-{pt.from_bed.bed_code}",
                "to_room": f"{pt.to_bed.room.block.hostel.code} R-{pt.to_bed.room.room_number} Bed-{pt.to_bed.bed_code}",
                "x": round(nx, 1),
                "y": round(ny, 1),
                "label_x": round(nx, 1),
                "label_y": round(ny + 30, 1),
                "idx": idx + 1,
            })

        edges = []
        for i in range(k):
            src = nodes[i]
            dst = nodes[(i + 1) % k]
            dx = dst["x"] - src["x"]
            dy = dst["y"] - src["y"]
            dist = math.sqrt(dx * dx + dy * dy) or 1
            r_node = 22
            x1 = round(src["x"] + (dx / dist) * r_node, 1)
            y1 = round(src["y"] + (dy / dist) * r_node, 1)
            x2 = round(dst["x"] - (dx / dist) * (r_node + 8), 1)
            y2 = round(dst["y"] - (dy / dist) * (r_node + 8), 1)
            mid_x = (x1 + x2) / 2
            mid_y = (y1 + y2) / 2
            # Curvature
            perp_x = round(-(y2 - y1) / dist * 14, 1)
            perp_y = round((x2 - x1) / dist * 14, 1)
            edges.append({
                "path": f"M {x1} {y1} Q {round(mid_x + perp_x, 1)} {round(mid_y + perp_y, 1)} {x2} {y2}",
                "src": src["student"],
                "dst": dst["student"],
            })

        proposal.svg_nodes = nodes
        proposal.svg_edges = edges

    # Recent Audit / Approval Activity
    recent_approvals = ApprovalRecord.objects.filter(
        institution_id=approver.institution_id
    ).select_related("proposal", "approver").order_by("-created_at")[:10]

    context = {
        "approver": approver,
        "scoped_proposals": scoped_proposals,
        "pending_count": len(scoped_proposals),
        "recent_approvals": recent_approvals,
    }

    return render(request, "approvals/console.html", context)
