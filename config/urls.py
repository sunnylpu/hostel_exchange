from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from apps.core.views import health_check, readiness_check

urlpatterns = [
    path("admin/", admin.site.urls),
    
    # Observability Probes
    path("health", health_check, name="health_check"),
    path("ready", readiness_check, name="readiness_check"),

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
