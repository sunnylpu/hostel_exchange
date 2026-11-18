import time
import random
import pytest
from apps.matching.algorithms import DepthBoundedCycleDetector

class TestMatchingBenchmark:
    def test_2000_requests_cycle_detection_under_5_seconds(self):
        """
        NFR 3.5.1 Performance Benchmark:
        Verifies cycle detection across 2,000 open requests (up to cycle length 5)
        completes in strictly under 5.0 seconds.
        """
        num_requests = 2000
        num_hostels = 10
        num_categories = 6

        # Generate 2,000 synthetic vertex IDs
        vertex_ids = [f"req_{i:04d}" for i in range(num_requests)]

        # Assign each vertex an allocated hostel/room category and preferences
        random.seed(42)  # Deterministic test
        adjacency_list = {v_id: [] for v_id in vertex_ids}

        # Each request targets 2 other hostels on average
        for i, u_id in enumerate(vertex_ids):
            # Target 2 to 4 candidates in a bounded neighborhood to simulate realistic dense hostel clusters
            cluster_start = (i // 50) * 50
            candidate_pool = [
                vertex_ids[k] for k in range(cluster_start, min(num_requests, cluster_start + 50))
                if vertex_ids[k] != u_id
            ]
            # Connect to 3-5 neighbors
            num_edges = min(4, len(candidate_pool))
            adjacency_list[u_id] = random.sample(candidate_pool, num_edges)

        start_time = time.monotonic()
        cycles = DepthBoundedCycleDetector.find_cycles(
            adjacency_list=adjacency_list,
            max_depth=5,
            timeout_seconds=5.0
        )
        elapsed_seconds = time.monotonic() - start_time

        print(f"\n[BENCHMARK] Processed {num_requests} requests. Cycles found: {len(cycles)}. Elapsed: {elapsed_seconds:.3f}s")

        # NFR Assertion: strictly under 5.0 seconds
        assert elapsed_seconds < 5.0, f"Cycle search took {elapsed_seconds:.2f}s, exceeding 5.0s SLA!"
        assert len(cycles) > 0, "Benchmark graph should contain valid cycles."
