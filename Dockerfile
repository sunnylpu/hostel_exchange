# ==============================================================================
# Multi-Stage Production Dockerfile for EduRev Hostel Room Exchange (P04)
# Track P: Python 3.12 / 3.14 + Django 5.x + PostgreSQL 16 + Celery + ReportLab
# ==============================================================================

# Stage 1: Build Dependencies & Wheels
FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip wheel --no-cache-dir --wheel-dir /build/wheels -r requirements.txt


# Stage 2: Minimal Hardened Production Runtime
FROM python:3.12-slim-bookworm AS runner

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    PORT=8000

WORKDIR /app

# Install runtime shared libraries only (PostgreSQL client, font libraries for ReportLab)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    libjpeg62-turbo \
    zlib1g \
    libfreetype6 \
    && rm -rf /var/lib/apt/lists/*

# Security Hardening: Create non-root system user
RUN groupadd -g 10001 django && \
    useradd -u 10001 -g django -s /bin/bash -m django

# Copy pre-built wheels from Stage 1
COPY --from=builder /build/wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* && \
    rm -rf /wheels

# Copy application source code
COPY --chown=django:django . /app

# Ensure media and static directories exist with proper permissions
RUN mkdir -p /app/media /app/staticfiles && \
    chown -R django:django /app/media /app/staticfiles

USER django

EXPOSE 8000

# Accessible Health Check Probe
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "4", "--threads", "2"]
