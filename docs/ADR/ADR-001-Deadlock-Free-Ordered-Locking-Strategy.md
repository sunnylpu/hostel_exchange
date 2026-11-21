# ADR-001: Deadlock-Free Ordered Row-Locking Strategy for Multi-Party Bed Swaps

- **Status**: Accepted
- **Date**: 2026-11-22
- **Author**: Sunny Tyagi (Reg No: 12311029)
- **Course**: INT253 / EduRev Project P04
- **Technical Context**: Module M6 (Atomic Swap Execution) / SRS Section 3.2.6

---

## 1. Context and Problem Statement

In the EduRev Hostel Room Exchange Platform, room swaps involve cyclic rotations of length $k \in \{2, 3, 4, 5\}$. When a proposal is approved by administrative authorities, the platform must commit the rotation atomically:
1. Vacate all $k$ currently occupied beds.
2. Re-allocate each bed to its designated recipient in the rotation chain.
3. Update $k$ corresponding `ExchangeRequest` records to `COMPLETED`.
4. Generate $k$ immutable `TransferRecord` entries.

Under high administrative concurrency, multiple wardens may simultaneously approve distinct proposals whose participant sets overlap on one or more beds (e.g., Transaction $T_1$ attempting to swap beds $\{B_1, B_2\}$ while Transaction $T_2$ simultaneously attempts to swap beds $\{B_2, B_3\}$ or $\{B_2, B_1\}$). If transactions acquire database row locks in arbitrary order, circular wait conditions emerge, triggering PostgreSQL deadlock aborts (`ERROR: deadlock detected` / SQLSTATE `40P01`) and leaving database state vulnerable to race-conditioned double bookings.

---

## 2. Decision: Dijkstra's Resource Hierarchy Protocol

We enforce **Dijkstra's Resource Hierarchy Protocol** across all database row lock acquisitions in `AtomicSwapExecutor`. 

Specifically, inside `transaction.atomic()`:
1. All target bed primary keys $\{b_1, b_2, \dots, b_k\}$ are collected and sorted in strictly ascending alphanumeric order:
   $$\text{sorted\_bed\_ids} = \text{sort\_ascending}(\{b_1, b_2, \dots, b_k\})$$
2. Row-level exclusive locks are acquired in this exact canonical order:
   ```python
   locked_beds = list(
       Bed.objects.select_for_update()
       .filter(id__in=sorted_bed_ids)
       .order_by("id")
   )
   ```
3. All corresponding request primary keys are similarly sorted and locked in strictly ascending order:
   ```python
   locked_requests = list(
       ExchangeRequest.objects.select_for_update()
       .filter(id__in=sorted_request_ids)
       .order_by("id")
   )
   ```
4. **Precondition State Drift Verification**: Prior to executing mutations, the executor asserts that every locked bed is still currently occupied by its expected cycle participant. If any bed's active occupant has drifted (e.g., due to a competing proposal that committed a millisecond earlier), the transaction raises `ConcurrencyConflictException`, rolls back all mutations, and marks the proposal `INVALIDATED_CONFLICT`.

---

## 3. Mathematical Correctness Proof of Deadlock Freedom

### 3.1 Formal Model
Let $R = \{r_1, r_2, \dots, r_m\}$ be the finite set of lockable database row resources (beds and exchange requests).  
Define a strict total ordering relation $\prec$ over $R$ such that for any two distinct resources $r_i, r_j \in R$, either $r_i \prec r_j$ or $r_j \prec r_i$ (e.g., natural ordering of UUID / integer primary keys).

Let $T = \{T_1, T_2, \dots, T_n\}$ be the set of concurrent database transactions.  
Define the **Wait-For Graph** $G_{\text{wait}} = (T, E)$, a directed graph where a directed edge $(T_a \to T_b) \in E$ indicates that transaction $T_a$ is blocked waiting for a row resource currently held by transaction $T_b$.

### 3.2 Invariant Mandate
**Ordered Acquisition Rule**: A transaction $T_a$ holding a lock on resource $r_x$ may request a lock on resource $r_y$ if and only if:
$$r_x \prec r_y$$

### 3.3 Theorem (Deadlock Freedom)
If all concurrent transactions adhere to the Ordered Acquisition Rule, the wait-for graph $G_{\text{wait}}$ contains no directed cycles, and system deadlocks are mathematically impossible.

### 3.4 Proof by Contradiction
Assume, for the sake of contradiction, that a deadlock occurs.  
By the Coffman deadlock conditions, a deadlock in $G_{\text{wait}}$ requires the existence of a directed cycle of length $m \ge 2$:
$$T_1 \to T_2 \to T_3 \to \dots \to T_m \to T_1$$

For each directed edge $(T_i \to T_{i+1})$, transaction $T_i$ is waiting for a resource $r_{(i+1)}$ held by transaction $T_{i+1}$.  
Let $\max(T_i)$ denote the maximum resource index under $\prec$ currently held by transaction $T_i$.  
Since transaction $T_i$ is requesting $r_{(i+1)}$, by the Ordered Acquisition Rule, all future resources requested by $T_i$ must be strictly greater than any resource it currently holds:
$$\max(T_i) \prec r_{(i+1)}$$

Furthermore, since transaction $T_{i+1}$ already holds $r_{(i+1)}$, the maximum resource held by $T_{i+1}$ must satisfy:
$$r_{(i+1)} \preceq \max(T_{i+1})$$

Combining these inequalities across edge $(T_i \to T_{i+1})$ yields:
$$\max(T_i) \prec \max(T_{i+1})$$

Applying this relation transitively along the cycle $T_1 \to T_2 \to \dots \to T_m \to T_1$:
$$\max(T_1) \prec \max(T_2) \prec \max(T_3) \prec \dots \prec \max(T_m) \prec \max(T_1)$$

By the transitivity of strict total order $\prec$:
$$\max(T_1) \prec \max(T_1)$$

This is a direct contradiction with the irreflexive property of strict order relations ($x \not\prec x, \forall x$).  
Therefore, no directed cycle can exist in $G_{\text{wait}}$.  
Hence, **deadlock is mathematically impossible under the strictly ascending ordered row-locking protocol**. $\blacksquare$

---

## 4. Consequences

### Positive Consequences
- **Zero Deadlocks**: PostgreSQL will never abort swap executions due to circular wait conditions (`40P01`).
- **Strict Atomicity**: State drift detection combined with database-level `transaction.atomic()` guarantees that competing proposals roll back cleanly without partial bed mutations.
- **Single Bed Occupancy Invariant**: Double booking is rendered impossible even under concurrent burst submissions.

### Negative / Trade-Off Consequences
- **Sequential Lock Acquisition Overhead**: The lock acquisition time scales linearly with cycle length $k$ ($O(k \log k)$ sorting + $O(k)$ lock queries). Since $k \le 5$, this overhead is negligible ($< 4\text{ ms}$).
