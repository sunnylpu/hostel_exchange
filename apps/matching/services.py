from typing import Dict, List, Optional, Tuple
from datetime import timedelta
import logging
from django.db import transaction
from django.utils import timezone
from apps.policy.services import PolicyEngine
from apps.exchanges.models import (
    ExchangeRequest,
    ExchangeRequestStatus,
    ExchangeProposal,
    ProposalStatus,
    ProposalParticipant,
    ParticipantDecision
)
from apps.matching.graph import PreferenceGraphBuilder, VertexMeta
from apps.matching.algorithms import DepthBoundedCycleDetector
from apps.matching.ranker import CycleRanker, RankedCycle

logger = logging.getLogger(__name__)

class MatchingEngineService:
    """
    Coordinates Graph Cycle Detection and Atomic Proposal Generation (Module M3).
    Ensures non-overlapping participant selection and deadlock-safe request locking.
    """

    @classmethod
    def run_cycle_detection(
        cls,
        institution_id: str,
        max_chain_length: Optional[int] = None,
        auto_lock_top: bool = False
    ) -> Dict:
        policy = PolicyEngine.get_active_policy(institution_id)
        max_depth = max_chain_length or policy.max_chain_length

        # 1. Build directed graph
        adj_list, vertices_meta, request_map = PreferenceGraphBuilder.build_graph(institution_id)

        # 2. Depth-bounded cycle detection (< 5s timeout enforced)
        cycles = DepthBoundedCycleDetector.find_cycles(
            adjacency_list=adj_list,
            max_depth=max_depth,
            timeout_seconds=5.0
        )

        # 3. Multi-factor cycle ranking
        ranked_cycles = CycleRanker.rank_cycles(cycles, vertices_meta, request_map)

        proposals_created = []
        if auto_lock_top and ranked_cycles:
            proposals_created = cls.lock_non_overlapping_proposals(
                institution_id=institution_id,
                ranked_cycles=ranked_cycles,
                request_map=request_map,
                ttl_hours=policy.proposal_ttl_hours
            )

        return {
            "institution_id": institution_id,
            "open_requests_count": len(request_map),
            "cycles_found_count": len(cycles),
            "ranked_cycles": [
                {
                    "cycle_request_ids": rc.cycle,
                    "cycle_length": rc.cycle_length,
                    "score": rc.score,
                    "average_wait_days": rc.average_wait_days
                }
                for rc in ranked_cycles
            ],
            "proposals_created_count": len(proposals_created),
            "created_proposal_ids": [str(p.id) for p in proposals_created]
        }

    @classmethod
    def lock_non_overlapping_proposals(
        cls,
        institution_id: str,
        ranked_cycles: List[RankedCycle],
        request_map: Dict[str, ExchangeRequest],
        ttl_hours: int = 48
    ) -> List[ExchangeProposal]:
        locked_vertex_ids = set()
        created_proposals = []

        for rc in ranked_cycles:
            # Check overlap
            if any(req_id in locked_vertex_ids for req_id in rc.cycle):
                continue  # Disjoint/non-overlapping cycle selection

            try:
                proposal = cls.lock_cycle_into_proposal(
                    institution_id=institution_id,
                    ranked_cycle=rc,
                    request_map=request_map,
                    ttl_hours=ttl_hours
                )
                if proposal:
                    created_proposals.append(proposal)
                    locked_vertex_ids.update(rc.cycle)
            except Exception as e:
                logger.warning("Failed to atomically lock cycle %s: %s", rc.cycle, str(e))
                continue

        return created_proposals

    @classmethod
    def lock_cycle_into_proposal(
        cls,
        institution_id: str,
        ranked_cycle: RankedCycle,
        request_map: Dict[str, ExchangeRequest],
        ttl_hours: int = 48
    ) -> Optional[ExchangeProposal]:
        cycle_ids = list(ranked_cycle.cycle)
        k = len(cycle_ids)

        with transaction.atomic():
            # Acquire row locks in strictly sorted order to prevent deadlocks
            locked_requests = list(
                ExchangeRequest.objects.filter(
                    id__in=cycle_ids,
                    institution_id=institution_id
                ).order_by("id").select_for_update()
            )

            # Pre-condition: All requests must still exist and be in OPEN status
            if len(locked_requests) != k:
                return None
            if not all(r.status == ExchangeRequestStatus.OPEN for r in locked_requests):
                return None

            # 1. Create ExchangeProposal record
            proposal = ExchangeProposal.objects.create(
                institution_id=institution_id,
                cycle_length=k,
                status=ProposalStatus.PENDING_ACCEPTANCE,
                score=ranked_cycle.score,
                expires_at=timezone.now() + timedelta(hours=ttl_hours)
            )

            # 2. Transition requests from OPEN to LOCKED_IN_PROPOSAL
            for req in locked_requests:
                req.status = ExchangeRequestStatus.LOCKED_IN_PROPOSAL
                req.save(update_fields=["status", "updated_at"])

            # 3. Create ordered ProposalParticipant rows
            req_by_id = {str(r.id): r for r in locked_requests}
            for i in range(k):
                u_id = cycle_ids[i]
                v_id = cycle_ids[(i + 1) % k]  # Target bed owner in rotation

                req_u = req_by_id[u_id]
                req_v = req_by_id[v_id]

                ProposalParticipant.objects.create(
                    institution_id=institution_id,
                    proposal=proposal,
                    request=req_u,
                    student=req_u.student,
                    from_bed=req_u.current_bed,
                    to_bed=req_v.current_bed,
                    rotation_order=i + 1,
                    decision=ParticipantDecision.PENDING
                )

            return proposal
