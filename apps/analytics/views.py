from django.http import HttpResponse
from rest_framework import status, views, permissions
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from apps.accounts.permissions import IsDeanOrAdmin
from apps.analytics.models import AuditEntry
from apps.analytics.serializers import AuditEntrySerializer
from apps.analytics.services.analytics_service import OperationalAnalyticsService

class AnalyticsOverviewView(views.APIView):
    permission_classes = [IsDeanOrAdmin]

    @extend_schema(
        summary="Retrieve executive KPI overview (Module M7)",
        responses={200: OpenApiResponse(description="Executive KPI summary metrics")}
    )
    def get(self, request):
        kpis = OperationalAnalyticsService.get_kpi_overview(request.user.institution_id)
        return Response(kpis, status=status.HTTP_200_OK)


class CycleDistributionView(views.APIView):
    permission_classes = [IsDeanOrAdmin]

    @extend_schema(
        summary="Retrieve cycle length distribution statistics (2-way vs 3/4/5-way)",
        responses={200: OpenApiResponse(description="Cycle distribution counts")}
    )
    def get(self, request):
        data = OperationalAnalyticsService.get_cycle_distribution(request.user.institution_id)
        return Response(data, status=status.HTTP_200_OK)


class WardenSLAReportView(views.APIView):
    permission_classes = [IsDeanOrAdmin]

    @extend_schema(
        summary="Retrieve warden review turnaround SLA metrics",
        responses={200: OpenApiResponse(description="Turnaround time statistics")}
    )
    def get(self, request):
        sla = OperationalAnalyticsService.get_warden_turnaround_sla(request.user.institution_id)
        return Response(sla, status=status.HTTP_200_OK)


class DemandHeatmapView(views.APIView):
    permission_classes = [IsDeanOrAdmin]

    @extend_schema(
        summary="Retrieve student demand heatmap across hostels and room categories",
        responses={200: OpenApiResponse(description="Demand heatmap aggregation")}
    )
    def get(self, request):
        heatmap = OperationalAnalyticsService.get_demand_heatmap(request.user.institution_id)
        return Response(heatmap, status=status.HTTP_200_OK)


class P03ExportView(views.APIView):
    permission_classes = [IsDeanOrAdmin]

    @extend_schema(
        summary="Export demand feedback data for P03 Hostel Allocation algorithm",
        parameters=[
            OpenApiParameter("export_format", str, description="Export format: json or csv", required=False)
        ],
        responses={
            200: OpenApiResponse(description="Export payload (JSON or downloadable CSV)")
        }
    )
    def get(self, request):
        format_type = (request.query_params.get("export_format") or request.query_params.get("file_format") or "json").lower()
        export_output = OperationalAnalyticsService.export_p03_demand_data(
            request.user.institution_id,
            format_type=format_type
        )
        if format_type == "csv":
            response = HttpResponse(export_output, content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="P04_Demand_Feedback_P03.csv"'
            return response

        return Response(export_output, status=status.HTTP_200_OK)


class AuditLogListView(views.APIView):
    permission_classes = [IsDeanOrAdmin]

    @extend_schema(
        summary="Query tamper-proof append-only audit trail logs (FR-07)",
        parameters=[
            OpenApiParameter("action", str, description="Filter by AuditAction code", required=False),
            OpenApiParameter("target_model", str, description="Filter by target model name", required=False),
        ],
        responses={200: AuditEntrySerializer(many=True)}
    )
    def get(self, request):
        qs = AuditEntry.objects.filter(
            institution_id=request.user.institution_id
        ).select_related("actor")

        action = request.query_params.get("action")
        if action:
            qs = qs.filter(action=action)

        target_model = request.query_params.get("target_model")
        if target_model:
            qs = qs.filter(target_model=target_model)

        # Pagination: return top 50 records
        records = qs[:50]
        serializer = AuditEntrySerializer(records, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
