# ADR-002: Depth-Bounded Directed Graph Cycle Detection Algorithm

- **Status**: Accepted
- **Date**: 2026-11-22
- **Author**: Sunny Tyagi (Reg No: 12311029)
- **Course**: INT253 / EduRev Project P04
- **Technical Context**: Module M3 (Cycle Detection & Matching Engine) / SRS Section 3.2.3

---

## 1. Context and Problem Statement

A fundamental capability of the EduRev platform is discovering valid room exchange opportunities among resident students. While 2-party direct swaps ($A \leftrightarrow B$) are straightforward, institutional requirements mandate finding multi-party rotation chains up to length $k=5$ ($A \to B \to C \to D \to E \to A$) to resolve complex preference deadlocks.

With an active intake of $N = 2,000$ open exchange requests, finding cycles in an arbitrary directed graph is computationally intensive. General cycle enumeration (e.g. Johnson's algorithm) has time complexity $O((V + E)(C + 1))$, where $C$ is the number of elementary cycles. In dense preference graphs, $C$ can grow exponentially, leading to catastrophic server timeouts. The SRS mandates that cycle detection must complete in **$< 5.0$ seconds** for 2,000 requests.

---

## 2. Decision: Depth-Bounded DFS with Canonical Deduplication

We implemented a custom **Depth-Bounded Depth-First Search (DFS)** algorithm tailored for room exchange preference topologies:

1. **Preference Graph Modeling**:
   - Each active request $u$ forms a vertex $u \in V$.
   - A directed edge $(u, v) \in E$ exists if and only if:
     - Student $u$ finds the bed/room currently held by student $v$ compatible with their submitted target preferences (matching hostel code, room type, and specific room target if set).
     - Institutional policy rules are satisfied (cooling-off passed, gender segregation matching).

2. **Depth Bounding ($k \in [2, 5]$)**:
   - Traversal depth is strictly capped at $k_{\max} = 5$.
   - The search tree depth is pruned immediately whenever $\text{length}(\text{path}) > k_{\max}$.

3. **Canonical Cycle Deduplication**:
   - In a directed cycle $u_1 \to u_2 \dots \to u_k \to u_1$, there are $k$ cyclic permutations representing the exact same swap.
   - To eliminate duplicates without expensive graph isomorphism checks, we enforce that a cycle is recorded if and only if its starting vertex is the minimum identifier among all vertices in the cycle:
     $$u_1 = \min_{1 \le i \le k} \{u_i\}$$
   - Any permutation where $u_1 \ne \min(u_i)$ is discarded in $O(1)$ time.

4. **Multi-Objective Heuristic Ranking**:
   Detected candidate cycles are scored and ranked via a composite heuristic formula:
   $$\text{Score} = w_1 \cdot S_{\text{match}} + w_2 \cdot S_{\text{age}} - w_3 \cdot P_{\text{length}}$$
   - $S_{\text{match}}$: Room category and hostel preference alignment score.
   - $S_{\text{age}}$: First-In-First-Out (FIFO) queue seniority based on request creation timestamp.
   - $P_{\text{length}}$: Penalty term for larger rotation chains to favor simpler direct swaps when preference scores are comparable.

5. **Circuit Breaker Timeout (5.0s SLA)**:
   - The traversal checks elapsed wall-clock time after exploring each subtree.
   - If execution exceeds 5.0 seconds, search halts gracefully and returns the top candidate cycles discovered up to that point.

---

## 3. Complexity Analysis

Let $V$ be the number of active exchange requests ($|V| \le 2,000$) and $d$ be the average out-degree per vertex (typically $d \le 15$ due to hostel and gender segregation constraints).

- **Search Tree Exploration**: For each start node $v \in V$, depth-bounded DFS explores paths up to depth $k$. The maximum number of explored paths per node is $O(d^{k-1})$.
- **Total Time Complexity**:
  $$O\left(V \cdot d^{k_{\max}-1}\right)$$
  For $k_{\max} = 5$ and average out-degree $d \approx 8$, the search explores $\approx 2,000 \times 8^4 = 8.19 \times 10^6$ operations in the worst case, completing well under 1.5 seconds in Python/PyPy and easily satisfying the $< 5.0\text{ s}$ SLA.
- **Space Complexity**:
  $$O(V + E + k_{\max})$$
  Path stack consumes $O(k_{\max}) = O(5)$ memory, while the adjacency list representation consumes $O(V + E)$ memory ($< 25\text{ MB}$).

---

## 4. Consequences

### Positive Consequences
- **Guaranteed Bounded Runtime**: Prevents exponential explosion and server denial of service.
- **Zero Duplicate Proposals**: Canonical representation ensures only unique cycles are generated and presented to students and wardens.
- **High User Satisfaction**: Heuristic scoring prioritizes high-affinity swaps while maintaining queue fairness via FIFO age weighting.
