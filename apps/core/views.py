from django.http import JsonResponse
from django.db import connection
from django.core.cache import cache

def health_check(request):
    """Unauthenticated liveness probe (FR Observability Probes)."""
    return JsonResponse(
        {
            "status": "healthy",
            "service": "p04-hostel-room-exchange",
            "version": "1.0.0"
        },
        status=200
    )

def readiness_check(request):
    """Readiness probe checking database and cache connectivity (FR Observability Probes)."""
    checks = {"database": False, "cache": False}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = True
    except Exception as e:
        checks["database_error"] = str(e)

    try:
        cache.set("readiness_probe", "1", timeout=5)
        if cache.get("readiness_probe") == "1":
            checks["cache"] = True
    except Exception as e:
        checks["cache_error"] = str(e)

    all_ready = checks["database"] and checks["cache"]
    status_code = 200 if all_ready else 503
    return JsonResponse({"ready": all_ready, "checks": checks}, status=status_code)
