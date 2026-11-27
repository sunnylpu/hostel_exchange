import json
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from apps.accounts.models import UserRole
from apps.policy.models import PolicyRule
from apps.analytics.models import AuditEntry, AuditAction
from apps.analytics.services.analytics_service import OperationalAnalyticsService
from apps.analytics.services.audit_service import AuditLogger
from apps.core.exceptions import P04BaseException

@login_required(login_url="ui_login")
def admin_portal_view(request):
    """
    Hostel Administration & Executive Analytics Portal (Module M7 / FR-07).
    Provides KPI overview, Chart.js interactive charts, live policy configuration,
    searchable audit trail, and one-click P03 demand matrix exports.
    """
    user = request.user
    allowed_roles = [UserRole.HOSTEL_ADMIN, UserRole.DEAN_SW, UserRole.CHIEF_WARDEN]
    if user.role not in allowed_roles and not user.is_superuser:
        raise PermissionDenied("Access restricted to Hostel Administrators, Deans, and Chief Warden.")

    institution_id = user.institution_id or "LPU_MAIN"

    # Handle Policy Update POST
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update_policy":
            try:
                cooling_off = int(request.POST.get("cooling_off_days", 30))
                ttl = int(request.POST.get("proposal_ttl_hours", 48))
                max_chain = int(request.POST.get("max_chain_length", 5))

                policy = PolicyRule.objects.filter(institution_id=institution_id, is_active=True).first()
                if not policy:
                    policy = PolicyRule.objects.create(institution_id=institution_id)

                old_cooling = policy.cooling_off_days
                policy.cooling_off_days = cooling_off
                policy.proposal_ttl_hours = ttl
                policy.max_chain_length = max_chain
                policy.save()

                AuditLogger.log_event(
                    action=AuditAction.REQUEST_MODIFIED,
                    actor=user,
                    target_instance=policy,
                    changes={"cooling_off_days": [old_cooling, cooling_off], "ttl_hours": ttl}
                )
                messages.success(request, "Institutional policy rules successfully updated in database!")
            except Exception as exc:
                messages.error(request, f"Failed to update policy: {str(exc)}")
            return redirect("ui_admin_portal")

        elif action == "trigger_matching":
            from apps.matching.services import MatchingEngineService
            try:
                res = MatchingEngineService.run_cycle_detection(
                    institution_id=institution_id,
                    auto_lock_top=True
                )
                if res["proposals_created_count"] > 0:
                    messages.success(
                        request,
                        f"Matching Engine executed! Found {res['cycles_found_count']} cycle(s) and created {res['proposals_created_count']} proposal(s). Participants can now vote on their dashboards!"
                    )
                else:
                    messages.info(
                        request,
                        f"Matching Engine executed: Analyzed {res['open_requests_count']} open request(s). No closed cyclic matches found yet (students need complementary preferences)."
                    )
            except Exception as exc:
                messages.error(request, f"Matching engine execution error: {str(exc)}")
            return redirect("ui_admin_portal")

    # Fetch Real-time Analytics Data
    kpi_data = OperationalAnalyticsService.get_kpi_overview(institution_id)
    cycle_data = OperationalAnalyticsService.get_cycle_distribution(institution_id)
    sla_data = OperationalAnalyticsService.get_warden_turnaround_sla(institution_id)
    demand_data = OperationalAnalyticsService.get_demand_heatmap(institution_id)

    # Active Policy
    policy = PolicyRule.objects.filter(institution_id=institution_id, is_active=True).first()
    if not policy:
        policy = PolicyRule.objects.create(institution_id=institution_id)

    # Audit Trail Filter
    action_filter = request.GET.get("action_filter")
    audit_qs = AuditEntry.objects.filter(institution_id=institution_id)
    if action_filter:
        audit_qs = audit_qs.filter(action=action_filter)
    recent_audits = audit_qs.select_related("actor").order_by("-recorded_at")[:50]

    # Chart.js JSON Payloads
    chart_volume_labels = ["Open", "In Proposal", "Completed", "Withdrawn", "Expired"]
    chart_volume_values = [
        kpi_data["requests"]["open"],
        kpi_data["requests"]["locked"],
        kpi_data["requests"]["completed"],
        kpi_data["requests"]["withdrawn"],
        kpi_data["requests"]["expired"]
    ]

    chart_cycle_labels = [item["label"] for item in cycle_data["distribution"]]
    chart_cycle_values = [item["count"] for item in cycle_data["distribution"]]

    chart_demand_labels = [item["hostel_identifier"] for item in demand_data.get("top_requested_hostels", [])]
    chart_demand_values = [item["demand_count"] for item in demand_data.get("top_requested_hostels", [])]

    context = {
        "user": user,
        "kpi": kpi_data,
        "sla": sla_data,
        "policy": policy,
        "recent_audits": recent_audits,
        "audit_actions": AuditAction.choices,
        "selected_action_filter": action_filter,
        "chart_volume_json": json.dumps({"labels": chart_volume_labels, "values": chart_volume_values}),
        "chart_cycle_json": json.dumps({"labels": chart_cycle_labels, "values": chart_cycle_values}),
        "chart_demand_json": json.dumps({"labels": chart_demand_labels, "values": chart_demand_values}),
    }

    return render(request, "analytics/portal.html", context)
