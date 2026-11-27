from django.urls import path
from apps.analytics.views import (
    AnalyticsOverviewView,
    CycleDistributionView,
    WardenSLAReportView,
    DemandHeatmapView,
    P03ExportView,
    AuditLogListView
)

urlpatterns = [
    path("overview/", AnalyticsOverviewView.as_view(), name="analytics_overview"),
    path("cycles/", CycleDistributionView.as_view(), name="analytics_cycles"),
    path("warden-sla/", WardenSLAReportView.as_view(), name="analytics_warden_sla"),
    path("demand-heatmap/", DemandHeatmapView.as_view(), name="analytics_demand_heatmap"),
    path("export/p03/", P03ExportView.as_view(), name="analytics_export_p03"),
    path("export/demand-matrix/", P03ExportView.as_view(), name="analytics_export_demand_matrix"),
    path("audit-logs/", AuditLogListView.as_view(), name="analytics_audit_logs"),
]
