# ADR-003: Multi-Tenant Data Isolation and Invariant Enforcement Architecture

- **Status**: Accepted
- **Date**: 2026-11-22
- **Author**: Sunny Tyagi (Reg No: 12311029)
- **Course**: INT253 / EduRev Project P04
- **Technical Context**: Core Architecture & Multi-Tenancy / SRS Section 3.1 & 3.2

---

## 1. Context and Problem Statement

EduRev serves multiple universities and autonomous campus clusters under a SaaS operational model. While institutions share the same backend codebase and relational database cluster to minimize infrastructure overhead, tenant data isolation must be cryptographically and architecturally guaranteed:
1. No student, warden, or administrator of Institution $A$ may view, request, or modify bed allocations, exchange requests, or approval workflows of Institution $B$.
2. Room exchange graphs and cycle proposals must be strictly quarantined within tenant boundaries (a student in LPU cannot swap rooms with a student in another university).
3. System invariants (Single Bed Occupancy, Single Active Request) must be enforced independently per tenant.

---

## 2. Decision: Discriminator-Based Logical Multi-Tenancy

We adopted a **Discriminator-Based Logical Partitioning** strategy across all domain models:

1. **Base `TenantAwareModel` Abstract Class**:
   All entity models (`User`, `Hostel`, `Block`, `Room`, `Bed`, `BedOccupancy`, `ExchangeRequest`, `ExchangeProposal`, `ProposalParticipant`, `ApprovalRecord`, `TransferRecord`, `PolicyRule`, `AuditEntry`) inherit directly from `TenantAwareModel`:
   ```python
   class TenantAwareModel(TimeStampedModel):
       institution_id = models.CharField(
           max_length=64,
           db_index=True,
           help_text="Tenant institution identifier"
       )
       class Meta:
           abstract = True
   ```

2. **Scoped Composite Constraints**:
   Unique constraints are scoped to `institution_id` across all relational tables:
   - Unique student registration numbers:
     ```python
     UniqueConstraint(fields=["institution_id", "registration_number"], name="unique_reg_no_per_institution")
     ```
   - Single Active Request per Student:
     ```python
     UniqueConstraint(
         fields=["institution_id", "student"],
         condition=Q(status__in=["OPEN", "LOCKED_IN_PROPOSAL"]),
         name="single_active_request_per_student"
     )
     ```
   - Single Active Occupancy per Bed:
     ```python
     UniqueConstraint(
         fields=["institution_id", "bed"],
         condition=Q(is_active=True),
         name="single_active_occupant_per_bed"
     )
     ```
   - Single Active Bed per Student:
     ```python
     UniqueConstraint(
         fields=["institution_id", "student"],
         condition=Q(is_active=True),
         name="single_active_bed_per_student"
     )
     ```

3. **Application & View Layer Scoping**:
   All ORM queries, REST API ViewSets, UI templates, and graph matching algorithms take `institution_id = request.user.institution_id` as a mandatory filter parameter.

---

## 3. Consequences

### Positive Consequences
- **Total Data Isolation**: Cross-tenant queries are blocked at both application and database constraint levels.
- **Cost-Efficient Resource Utilization**: A single PostgreSQL cluster and Redis instance host multiple institutions without duplicating operational overhead.
- **Strict Invariant Verification**: Partial database indices enforce single-bed ownership and single-request limits deterministically at the storage layer.

### Negative / Trade-Off Consequences
- **Query Scoping Diligence**: Every new query must include `institution_id` in its filter set to prevent data leaks. This is mitigated by unit test suites asserting cross-tenant query boundaries.
