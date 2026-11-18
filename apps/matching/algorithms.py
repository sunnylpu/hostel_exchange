import time
from typing import Dict, List, Tuple, Set
from apps.core.exceptions import MatchingTimeoutException

class DepthBoundedCycleDetector:
    """
    Finds 2-party direct swaps and 3-to-5-party rotation cycles over a directed graph (Module M3).
    Implements depth-bounded DFS with canonical rotational deduplication and a hard 5.0-second timeout.
    """

    @classmethod
    def find_cycles(
        cls,
        adjacency_list: Dict[str, List[str]],
        max_depth: int = 5,
        timeout_seconds: float = 5.0
    ) -> List[Tuple[str, ...]]:
        start_time = time.monotonic()
        canonical_cycles: Set[Tuple[str, ...]] = set()

        # Sort vertices deterministically
        sorted_vertices = sorted(adjacency_list.keys())

        for start_vertex in sorted_vertices:
            # Check elapsed time
            if time.monotonic() - start_time > timeout_seconds:
                raise MatchingTimeoutException(
                    f"Cycle search exceeded hard timeout of {timeout_seconds}s."
                )

            # Visited path stack for current DFS branch
            path = [start_vertex]
            visited_set = {start_vertex}

            def dfs(current_vertex: str, depth: int):
                # Timeout check inside DFS
                if time.monotonic() - start_time > timeout_seconds:
                    raise MatchingTimeoutException(
                        f"Cycle search exceeded hard timeout of {timeout_seconds}s."
                    )

                for neighbor in adjacency_list.get(current_vertex, []):
                    # Canonical pruning: Only explore neighbors >= start_vertex
                    # This structurally prevents cyclic duplicate permutations!
                    if neighbor < start_vertex:
                        continue
                    elif neighbor == start_vertex:
                        # Found a cycle returning to start_vertex
                        if 2 <= depth <= max_depth:
                            cycle_tuple = tuple(path)
                            canonical_cycles.add(cycle_tuple)
                    elif neighbor not in visited_set and depth < max_depth:
                        visited_set.add(neighbor)
                        path.append(neighbor)
                        dfs(neighbor, depth + 1)
                        path.pop()
                        visited_set.remove(neighbor)

            dfs(start_vertex, depth=1)

        # Convert set of unique cycles to list
        return list(canonical_cycles)
