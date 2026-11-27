import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
app = application

# Auto-migration & seeding for serverless / ephemeral deployments
try:
    from django.db import connection
    from django.core.management import call_command
    table_names = connection.introspection.table_names()
    if "accounts_user" not in table_names:
        call_command("migrate", interactive=False)
        call_command("seed_phase1_data")
    else:
        from apps.accounts.models import User
        if not User.objects.filter(username="student_01").exists():
            call_command("seed_phase1_data")
except Exception as exc:
    import logging
    logging.getLogger("django").warning("Auto-migration/seeding in wsgi.py skipped: %s", exc)


