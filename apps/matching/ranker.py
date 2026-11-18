import time
from typing import Dict, List, Tuple
from dataclasses import dataclass
from apps.matching.graph import VertexMeta
from apps.exchanges.models import ExchangeRequest

@dataclass
class RankedCycle:
    cycle: Tuple[str, ...]
    cycle_length: int
    score: float
    average_wait_days: float

class CycleRanker:
    """
    Ranks detected candidate swap cycles according to preference match quality,
    FIFO wait-time fairness, and coordination risk (Module M3).
    """

    MATCH_WEIGHT_SPECIFIC_ROOM = 10.0
    MATCH_WEIGHT_CATEGORY_AND_HOSTEL = 5.0
    MATCH_WEIGHT_HOSTEL_ONLY = 2.0
    MATCH_WEIGHT_GENERIC = 1.0

    FIFO_WEIGHT_PER_DAY = 0.5
    CYCLE_LENGTH_PENALTY_PER_HOP = 1.5

    @classmethod
    def rank_cycles(
        cls,
        cycles: List[Tuple[str, ...]],
        vertices_meta: Dict[str, VertexMeta],
        request_map: Dict[str, ExchangeRequest]
    ) -> List[RankedCycle]:
        now_ts = time.time()
        ranked: List[RankedCycle] = []

        for cycle in cycles:
            k = len(cycle)
            match_quality_sum = 0.0
            wait_days_list = []

            for i in range(k):
                u_id = cycle[i]
                v_id = cycle[(i + 1) % k]  # Target bed owner

                req_u = request_map[u_id]
                v_meta = vertices_meta[v_id]
                u_meta = vertices_meta[u_id]

                # 1. Match Quality calculation
                if req_u.specific_target_room and str(req_u.specific_target_room.id) == v_meta.current_room_id:
                    match_quality_sum += cls.MATCH_WEIGHT_SPECIFIC_ROOM
                elif req_u.target_room_types and req_u.target_hostel_ids:
                    match_quality_sum += cls.MATCH_WEIGHT_CATEGORY_AND_HOSTEL
                elif req_u.target_hostel_ids:
                    match_quality_sum += cls.MATCH_WEIGHT_HOSTEL_ONLY
                else:
                    match_quality_sum += cls.MATCH_WEIGHT_GENERIC

                # 2. Wait days calculation
                wait_days = max(0.0, (now_ts - u_meta.created_at_ts) / 86400.0)
                wait_days_list.append(wait_days)

            avg_wait_days = sum(wait_days_list) / max(1, k)
            fifo_score = avg_wait_days * cls.FIFO_WEIGHT_PER_DAY
            length_penalty = (k - 2) * cls.CYCLE_LENGTH_PENALTY_PER_HOP

            composite_score = round(match_quality_sum + fifo_score - length_penalty, 2)

            ranked.append(RankedCycle(
                cycle=cycle,
                cycle_length=k,
                score=composite_score,
                average_wait_days=round(avg_wait_days, 1)
            ))

        # Sort descending by composite score, tie-breaker: shorter cycle first
        ranked.sort(key=lambda rc: (rc.score, -rc.cycle_length), reverse=True)
        return ranked
