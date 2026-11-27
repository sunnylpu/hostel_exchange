import os
import urllib.parse
from .base import *

DEBUG = os.environ.get("DEBUG", "False").lower() in ["true", "1"]

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "prod-hardened-key-edurev-int253-sunnytyagi-12311029-79f82d1c6e4a0b3e5f1d8c2b",
)

# Allow Vercel preview domains, custom domains, and local loopbacks
raw_hosts = os.environ.get(
    "ALLOWED_HOSTS",
    ".vercel.app,localhost,127.0.0.1,hostel-exchange-p04.edurev.edu.in,web,0.0.0.0",
)
ALLOWED_HOSTS = [h.strip() for h in raw_hosts.split(",") if h.strip()]

# Database: Support DATABASE_URL (Neon, Supabase, Railway) or Docker POSTGRES_HOST or SQLite fallback
db_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
if db_url:
    parsed = urllib.parse.urlparse(db_url)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": parsed.username or "postgres",
            "PASSWORD": parsed.password or "",
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
        }
    }
elif os.environ.get("POSTGRES_HOST") and (not os.environ.get("VERCEL") or os.environ.get("POSTGRES_HOST") not in ["db", "localhost", "127.0.0.1"]):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB", "hostel_exchange_p04"),
            "USER": os.environ.get("POSTGRES_USER", "postgres"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "postgres"),
            "HOST": os.environ.get("POSTGRES_HOST", "db"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": "/tmp/db.sqlite3" if os.environ.get("VERCEL") else BASE_DIR / "db.sqlite3",
        }
    }

# Cache: Support Redis or fallback to In-Memory Cache on serverless environments
redis_loc = os.environ.get("REDIS_URL")
if redis_loc:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": redis_loc,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "unique-serverless-cache",
        }
    }

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/0")

# Security Headers & SSL Edge Proxy
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = os.environ.get("SECURE_SSL_REDIRECT", "True").lower() in ["true", "1"]
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "True").lower() in ["true", "1"]
CSRF_COOKIE_SECURE = os.environ.get("CSRF_COOKIE_SECURE", "True").lower() in ["true", "1"]
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
