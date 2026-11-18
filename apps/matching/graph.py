from typing import Dict, List, Tuple
from dataclasses import dataclass
from apps.exchanges.models import ExchangeRequest, ExchangeRequestStatus
from apps.inventory.models import Bed, Room, Hostel

@dataclass
class VertexMeta:
    request_id: str
    student_id: str
    student_gender: str
    current_bed_id: str
    current_room_id: str
    current_hostel_id: str
    current_hostel_code: str
    current_room_category: str
    created_at_ts: float

class PreferenceGraphBuilder:
    """
    Constructs the directed preference graph G = (V, E) from all active OPEN requests (FR-03).
    A directed edge (u -> v) exists iff student v's current bed satisfies student u's target
    preferences and mutual block/gender compatibility rules.
    """

    @classmethod
    def build_graph(
        cls,
        institution_id: str,
        open_requests: List[ExchangeRequest] = None
    ) -> Tuple[Dict[str, List[str]], Dict[str, VertexMeta], Dict[str, ExchangeRequest]]:
        if open_requests is None:
            open_requests = list(
                ExchangeRequest.objects.filter(
                    institution_id=institution_id,
                    status=ExchangeRequestStatus.OPEN
                ).select_related(
                    "student",
                    "student__student_profile",
                    "current_bed",
                    "current_bed__room",
                    "current_bed__room__block",
                    "current_bed__room__block__hostel",
                    "specific_target_room"
                ).order_by("created_at")
            )

        vertices_meta: Dict[str, VertexMeta] = {}
        request_map: Dict[str, ExchangeRequest] = {}
        adjacency_list: Dict[str, List[str]] = {}

        # 1. Index vertex metadata
        for req in open_requests:
            req_id = str(req.id)
            student_gender = getattr(getattr(req.student, "student_profile", None), "gender", "M")
            bed = req.current_bed
            room = bed.room
            hostel = room.block.hostel

            vertices_meta[req_id] = VertexMeta(
                request_id=req_id,
                student_id=str(req.student.id),
                student_gender=student_gender,
                current_bed_id=str(bed.id),
                current_room_id=str(room.id),
                current_hostel_id=str(hostel.id),
                current_hostel_code=hostel.code,
                current_room_category=room.category,
                created_at_ts=req.created_at.timestamp()
            )
            request_map[req_id] = req
            adjacency_list[req_id] = []

        # 2. Construct directed edges (u -> v)
        for u_id, req_u in request_map.items():
            u_meta = vertices_meta[u_id]
            target_hostels = set(req_u.target_hostel_ids or [])
            target_types = set(req_u.target_room_types or [])
            specific_room_id = str(req_u.specific_target_room.id) if req_u.specific_target_room else None

            for v_id, req_v in request_map.items():
                if u_id == v_id:
                    continue  # Self-loops not permitted

                v_meta = vertices_meta[v_id]
                v_bed = req_v.current_bed
                v_hostel = v_bed.room.block.hostel
                v_room = v_bed.room

                # A. Gender compatibility: Student u must be allowed in Hostel of v
                if v_hostel.gender_segregation != "COED" and v_hostel.gender_segregation != u_meta.student_gender:
                    continue

                # B. Specific Room match: If u requested a specific room, v must be in that exact room
                if specific_room_id:
                    if str(v_room.id) != specific_room_id:
                        continue
                else:
                    # C. Target Hostel filtering
                    if target_hostels:
                        if (str(v_hostel.id) not in target_hostels) and (v_hostel.code not in target_hostels):
                            continue

                    # D. Target Room Category filtering
                    if target_types:
                        if v_room.category not in target_types:
                            continue

                # Directed edge: Student u wants Bed of v
                adjacency_list[u_id].append(v_id)

        return adjacency_list, vertices_meta, request_map
