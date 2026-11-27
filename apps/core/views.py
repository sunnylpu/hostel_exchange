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
        checks["db_vendor"] = connection.vendor
        checks["db_name"] = str(connection.settings_dict.get("NAME"))
        tables = connection.introspection.table_names()
        checks["tables_count"] = len(tables)
        checks["has_accounts_user"] = "accounts_user" in tables

        if not checks["has_accounts_user"]:
            # Auto-migrate and seed in request context if missing
            from django.core.management import call_command
            call_command("migrate", interactive=False)
            call_command("seed_phase1_data")
            tables = connection.introspection.table_names()
            checks["auto_migrated"] = True
            checks["tables_count_after"] = len(tables)

        from apps.accounts.models import User
        checks["user_count"] = User.objects.count()
        if checks["user_count"] == 0:
            from django.core.management import call_command
            call_command("seed_phase1_data")
            checks["user_count"] = User.objects.count()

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
