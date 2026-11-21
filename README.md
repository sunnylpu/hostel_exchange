# EduRev Hostel Room Exchange Platform (P04)

[![Python 3.12 / 3.14](https://img.shields.io/badge/Python-3.12%20%7C%203.14-blue.svg)](https://www.python.org/)
[![Django 5.x LTS](https://img.shields.io/badge/Django-5.1-green.svg)](https://www.djangoproject.com/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-blue.svg)](https://www.postgresql.org/)
[![Test Coverage 90%](https://img.shields.io/badge/Coverage-90%25-brightgreen.svg)](tests/)
[![Standards](https://img.shields.io/badge/Standards-IEEE%20830%20%7C%20EduRev%20CES-orange.svg)]()
[![Accessibility](https://img.shields.io/badge/Accessibility-WCAG%202.2%20AA-purple.svg)]()

> **Project ID**: P04  
> **Course**: INT253 Continuous Assessment 3  
> **Institution**: Lovely Professional University  
> **Student**: Sunny Tyagi  
> **Registration Number**: 12311029  
> **Architectural Track**: Track P (Python / Django)

---

## 1. Executive Summary & Capabilities

The **EduRev Hostel Room Exchange Platform** is an enterprise-grade multi-party room exchange and allocation platform designed to resolve residential room allocation conflicts across large university campuses.

### Key Capabilities & Invariants
- **Multi-Party Cycle Detection ($k \in [2, 5]$)**: Implements depth-bounded directed preference graph matching that detects direct swaps ($A \leftrightarrow B$) and multi-party rotation chains up to 5 participants ($A \to B \to C \to D \to E \to A$) in $< 5.0\text{ s}$ for 2,000 active requests.
- **Deadlock-Free Ordered Row-Locking (ADR-001)**: Enforces Dijkstra's Resource Hierarchy Protocol (`ORDER BY id ASC` before `SELECT ... FOR UPDATE`) to guarantee zero database deadlocks under high administrative concurrency.
- **Fail-Closed ERP Integration**: Re-verifies tuition fee clearance and proctorial disciplinary standing with strict fail-closed safety.
- **Time-Boxed All-or-Nothing Consensus**: Requires 100% unanimous participant acceptance within a 48-hour TTL. A single decline or timeout safely unlocks all non-declining participants' requests back to `OPEN`.
- **Hierarchical Warden Approvals**: Object-level scoping routing intra-hostel swaps to the assigned Hostel Warden, and cross-hostel rotations to the Chief Warden.
- **Tamper-Proof Audit Trail (DPDP Act 2023)**: Append-only audit log with ORM-enforced immutability and PII redaction.
- **ReportLab Vector PDF Transfer Orders**: Produces signed transfer certificates containing SHA-256 cryptographic verification hashes.
- **Responsive Mobile-First UI (WCAG 2.2 AA)**: Responsive down to 360px viewport with pure vector SVG directed cycle visualization.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Frontend [Presentation Layer (Mobile-First 360px - WCAG 2.2 AA)]
        DASH[Student Dashboard\n/dashboard/]
        CONSOLE[Warden Console & SVG Cycle Graph\n/approvals/console/]
        PORTAL[Admin Analytics & Policy\n/analytics/portal/]
    end

    subgraph Core [Domain Service Engines]
        REQ_SVC[Request Lifecycle Service\nM1: Single Active Request Invariant]
        GRAPH_SVC[Depth-Bounded Cycle Detector\nM3: k in 2..5 DFS with Canonical Deduplication]
        CONSENT_SVC[Consent Service\nM4: 100% Unanimous Voting & Celery Sweeper]
        APPROVAL_SVC[Hierarchical Routing Service\nM5: Intra-Hostel vs Chief Warden Gate]
        SWAP_SVC[Atomic Swap Executor\nM6: Deadlock-Free Ordered Row-Locking]
        AUDIT_SVC[Immutable Audit Logger\nM7: DPDP Act 2023 Compliant]
    end

    subgraph Storage [Infrastructure & External Adapters]
        PG[(PostgreSQL 16 Multi-Tenant DB)]
        REDIS[(Redis 7 Celery Broker & Cache)]
        MINIO[(MinIO S3 Vector PDF Storage)]
        ERP[ERP / SIS Adapter :Fail-Closed]
    end

    DASH --> REQ_SVC
    DASH --> CONSENT_SVC
    CONSOLE --> APPROVAL_SVC
    APPROVAL_SVC --> SWAP_SVC
    PORTAL --> AUDIT_SVC

    REQ_SVC --> PG
    GRAPH_SVC --> PG
    SWAP_SVC --> PG
    SWAP_SVC --> MINIO
    REQ_SVC --> ERP
    APPROVAL_SVC --> ERP
```

---

## 3. Quick-Start Guide

### Prerequisites
- Python 3.12+ (or 3.14)
- PostgreSQL 16 (or SQLite for local development)
- Docker & Docker Compose (optional for containerized deployment)

### Option A: Local Virtual Environment Setup

1. **Clone repository and enter directory**:
   ```bash
   cd "django project"
   ```

2. **Activate virtual environment**:
   ```bash
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Apply database migrations**:
   ```bash
   python manage.py migrate
   ```

4. **Seed initial campus data (3 Hostels, 90 Beds, 50 Resident Students, 6 Staff personas)**:
   ```bash
   python manage.py seed_phase1_data
   ```

5. **Start Django development server**:
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```

6. Open your browser at `http://127.0.0.1:8000/`.

---

### Option B: Docker Compose Multi-Container Orchestration

```bash
# Copy environment configuration
cp .env.example .env

# Build and start all 6 microservices
docker-compose up --build -d

# Verify all services are healthy
docker-compose ps
```

Services will be running at:
- **Web App**: `http://localhost:8000/`
- **OpenAPI 3.0 Documentation**: `http://localhost:8000/api/docs/`
- **MinIO Object Storage Console**: `http://localhost:9001/`

---

## 4. Pre-Seeded Demo Personas (1-Click Switcher)

Navigate to `http://localhost:8000/accounts/login/` to use the **Demo Persona Switcher**:

| Username | Role | Scope / Responsibility | Seeded Password |
| :--- | :--- | :--- | :--- |
| `student_01` | Student Resident | Eligible resident in Room 101, BH-1 | `Student@123` |
| `student_41` | Student Resident | Cooling-off active (recently allocated) | `Student@123` |
| `student_46` | Student Resident | ERP Fee clearance hold simulation | `Student@123` |
| `student_49` | Student Resident | ERP Disciplinary proctorial hold | `Student@123` |
| `warden_bh1` | Hostel Warden | Dr. Kalam Hall (BH-1 Intra-Hostel approvals) | `Warden@123` |
| `warden_bh2` | Hostel Warden | Tagore Hall (BH-2 Intra-Hostel approvals) | `Warden@123` |
| `chief_warden`| Chief Warden | Campus-wide & Cross-Hostel rotations | `Chief@123` |
| `admin_hostel`| Hostel Admin | Hot policy rules editor & KPI analytics | `Admin@123` |
| `dean_sw` | Dean Student Welfare| Executive oversight & DPDP audit logs | `Dean@123` |

---

## 5. Automated Verification & Test Execution

Run the complete automated test suite including the multi-threaded concurrency stress suite:

```bash
# Run all 64 automated tests with full coverage report
.venv/bin/pytest -v --cov=apps

# Run concurrency stress race condition test
.venv/bin/pytest tests/test_concurrency_stress.py -v

# Run 2,000-request cycle detection benchmark (< 5.0s SLA)
.venv/bin/pytest tests/test_matching_benchmark.py -v
```

---

## 6. Project Directory Layout

```
├── apps/
│   ├── core/              # Multi-tenant base models, health/readiness observability probes
│   ├── accounts/          # Custom User model, RBAC roles, Student & Warden profiles
│   ├── inventory/         # Hostels, Blocks, Rooms, Beds, P03 mirrored allocations
│   ├── integrations/      # Fail-closed external ERP client with local TTL cache
│   ├── policy/            # Database-driven PolicyRule and PolicyEngine evaluator
│   ├── exchanges/         # ExchangeRequest lifecycle & time-boxed proposal voting
│   ├── matching/          # Depth-bounded directed graph cycle detection & ranking
│   ├── approvals/         # Scoped warden approval console & SVG cycle visualizer
│   ├── transfers/         # Deadlock-free atomic swap executor & ReportLab vector PDF
│   └── analytics/         # Append-only DPDP Act audit trail & executive dashboard
├── templates/             # Accessible responsive HTML5 templates (Tailwind + Alpine.js)
├── docs/
│   ├── openapi.yaml       # OpenAPI 3.0 specification export
│   ├── RUNBOOK.md         # Operational procedures & emergency disaster recovery
│   └── ADR/               # Architecture Decision Records (ADR-001, ADR-002, ADR-003)
├── tests/                 # 64 unit, integration, and multi-threaded concurrency tests
├── Dockerfile             # Multi-stage production container build
├── docker-compose.yml     # Orchestration of web, celery, beat, db, redis, minio
└── README.md
```

---

## 7. Compliance & Statutory Governance

- **IEEE 830 Standard**: Software Requirements Specification compliance across all Functional Modules (M1–M7).
- **EduRev Common Engineering Standard (CES)**: Track P implementation conventions, multi-tenant isolation, fail-closed third-party integrations, and automated test coverage exceeding 85%.
- **Digital Personal Data Protection (DPDP) Act 2023**: Zero student PII persisted in application logs; cryptographic SHA-256 validation hashes on official transfer letters; 7-year statutory audit retention.
