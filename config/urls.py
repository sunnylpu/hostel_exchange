from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from apps.core.views import health_check, readiness_check
from apps.accounts.views import root_redirect_view
from apps.exchanges.views_ui import student_dashboard_view
from apps.approvals.views_ui import warden_console_view
from apps.analytics.views_ui import admin_portal_view

urlpatterns = [
    # Administration
    path("admin/", admin.site.urls),
    
    # Observability Probes
    path("health", health_check, name="health_check"),
    path("ready", readiness_check, name="readiness_check"),

    # Presentation Layer (Phase 6 UI)
    path("", root_redirect_view, name="ui_root"),
    path("accounts/", include("apps.accounts.urls")),
    path("dashboard/", student_dashboard_view, name="ui_student_dashboard"),
    path("approvals/console/", warden_console_view, name="ui_warden_console"),
    path("analytics/portal/", admin_portal_view, name="ui_admin_portal"),

    # REST APIs (v1)
    path("api/v1/", include("apps.exchanges.urls")),
    path("api/v1/matching/", include("apps.matching.urls")),
    path("api/v1/approvals/", include("apps.approvals.urls")),
    path("api/v1/transfers/", include("apps.transfers.urls")),
    path("api/v1/analytics/", include("apps.analytics.urls")),

    # API Documentation (OpenAPI 3)
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
