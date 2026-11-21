# EduRev Hostel Room Exchange Platform (P04) — Operational Runbook

> **Course**: INT253 Continuous Assessment 3  
> **Student**: Sunny Tyagi (Registration Number: 12311029)  
> **System Architecture**: Track P (Django 5.x LTS, PostgreSQL 16, Redis 7, Celery, ReportLab)  
> **Compliance Standards**: IEEE 830, EduRev Common Engineering Standard (CES), DPDP Act 2023

---

## 1. System Overview & Architecture Topology

```mermaid
flowchart TD
    Client[Web Browser / Mobile Viewport 360px] --> Web[Django / Gunicorn Web Service :8000]
    Web --> PG[(PostgreSQL 16 Primary DB)]
    Web --> Redis[(Redis 7 Broker & Cache)]
    Beat[Celery Beat Sweeper :Every 60s] --> Redis
    Worker[Celery Async Workers] --> Redis
    Worker --> MinIO[(MinIO / S3 PDF Bucket)]
    Worker --> PG
    Web --> ERP[University ERP/SIS API :Fail-Closed]
```

### Core Service Ports & Health Endpoints
- **Web App**: `http://localhost:8000/`
- **Liveness Probe**: `http://localhost:8000/health` (HTTP 200 `{"status": "healthy"}`)
- **Readiness Probe**: `http://localhost:8000/ready` (HTTP 200 `{"status": "ready", "database": "connected", "cache": "connected"}`)
- **OpenAPI 3.0 Swagger UI**: `http://localhost:8000/api/docs/`
- **MinIO Console**: `http://localhost:9001/` (User: `minioadmin` / Pass: `minioadmin123`)

---

## 2. Standard Operating Procedures (SOPs)

### SOP-01: Running Database Migrations in Production

#### Pre-requisite Checks
1. Confirm database connectivity using the readiness probe:
   ```bash
   curl -f http://localhost:8000/ready
   ```
2. Verify pending migrations without applying:
   ```bash
   python manage.py showmigrations
   ```

#### Execution
1. Apply migrations inside a maintenance window:
   ```bash
   docker-compose exec web python manage.py migrate --noinput
   ```
2. In case of migration failure:
   ```bash
   # Check migration status
   docker-compose exec web python manage.py showmigrations <app_name>
   # Rollback to previous migration state
   docker-compose exec web python manage.py migrate <app_name> <previous_migration_number>
   ```

---

### SOP-02: Celery Worker & Beat Sweeper Health Monitoring

#### Inspecting Worker & Queue Status
1. Check Celery worker active tasks:
   ```bash
   docker-compose exec celery_worker celery -A config inspect active
   ```
2. Ping all workers in cluster:
   ```bash
   docker-compose exec celery_worker celery -A config inspect ping
   ```
3. Inspect scheduled periodic tasks (Celery Beat):
   ```bash
   docker-compose exec celery_beat celery -A config inspect scheduled
   ```

#### Restarting Stalled Workers
```bash
docker-compose restart celery_worker celery_beat
```

---

### SOP-03: Fail-Closed External ERP Outage Recovery Drill

Per **FR-02 (Section 3.2.2.5)**, when the upstream ERP/SIS system is unreachable or experiences network partitioning, the platform enforces a **Fail-Closed** rule. All request submissions and proposal approvals are blocked with `ERPServiceUnavailableException` to prevent un-cleared financial or disciplinary moves.

#### Simulating ERP Outage Drill
1. To simulate ERP network failure locally, adjust `ERP_MOCK_FAILURE_PROBABILITY=1.0` in `.env`.
2. Verify that `POST /api/v1/requests/` and `POST /approvals/console/` return descriptive `503 Service Unavailable` errors.
3. Verify that zero partial bed allocations or corrupted states are persisted.
4. Restore `ERP_MOCK_FAILURE_PROBABILITY=0.0` and verify immediate operational resumption.

---

### SOP-04: Disaster Recovery & Tamper-Proof Audit Log Verification

Under **FR-07 (Section 3.2.7.2)** and the **Digital Personal Data Protection (DPDP) Act 2023**, the audit trail is immutable and must be retained for 7 years.

#### Verifying Immutability Guarantees
Run the automated immutability test asserting that ORM `update()` and `delete()` operations on `AuditEntry` raise `PermissionDenied`:
```bash
.venv/bin/pytest tests/test_audit_trail.py -v
```

#### Point-in-Time Database Backup
```bash
# Export compressed PostgreSQL dump
docker-compose exec db pg_dump -U postgres -Fc hostel_exchange_p04 > backup_$(date +%Y%m%d_%H%M%S).dump

# Point-in-time restore
docker-compose exec -T db pg_restore -U postgres -d hostel_exchange_p04 --clean < backup_file.dump
```

---

### SOP-05: Hot Reconfiguration of Institutional Policy Rules

Administrators can adjust key operational variables without restarting the application:
1. Navigate to `http://localhost:8000/analytics/portal/` as `admin_hostel` or `chief_warden`.
2. Click **⚙️ Edit Policy Rules**.
3. Adjust:
   - `cooling_off_days`: Minimum days resident must occupy room before requesting exchange (Default: `30`).
   - `proposal_ttl_hours`: Time-box window for 100% all-or-nothing voting (Default: `48`).
   - `max_chain_length`: Depth bound for cycle detection graph traversal (Default: `5`).
4. Click **Save Policy Rules**. Changes take effect immediately in database and graph search.
