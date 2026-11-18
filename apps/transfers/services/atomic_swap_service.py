from typing import List, Tuple
import logging
from django.db import transaction
from django.utils import timezone
from apps.inventory.models import Bed, BedOccupancy
from apps.exchanges.models import (
    ExchangeProposal,
    ProposalStatus,
    ExchangeRequest,
    ExchangeRequestStatus
)
from apps.transfers.models import TransferRecord
from apps.transfers.tasks import generate_transfer_pdf_task
from apps.analytics.services.audit_service import AuditLogger
from apps.analytics.models import AuditAction
from apps.core.exceptions import (
    P04BaseException,
    ConcurrencyConflictException
)

logger = logging.getLogger(__name__)

class AtomicSwapExecutor:
    """
    Implements Module M6 / FR-06: Atomic Occupancy Update & Transfer Record Generation.
    Executes multi-party bed rotations in a single ACID transaction governed by the
    Deadlock-Free Ordered Row-Locking Protocol (Section 3.7).
    """

    @classmethod
    def execute_swap(
        cls,
        proposal_id: str,
        auto_dispatch_pdf: bool = True
    ) -> Tuple[ExchangeProposal, List[TransferRecord]]:
        conflict_detected = False
        conflict_student_name = ""
        conflict_bed_code = ""

        try:
            with transaction.atomic():
                # 1. Lock Proposal
                proposal = ExchangeProposal.objects.select_for_update().filter(id=proposal_id).first()
                if not proposal:
                    raise P04BaseException("Exchange proposal not found.")

                if proposal.status == ProposalStatus.EXECUTED:
                    # Idempotent return
                    records = list(TransferRecord.objects.filter(proposal=proposal))
                    return proposal, records

                if proposal.status != ProposalStatus.APPROVED:
                    raise P04BaseException(
                        f"Cannot execute swap: Proposal must be in APPROVED status (Current status: {proposal.status})."
                    )

                participants = list(
                    proposal.participants.select_related("student", "from_bed", "to_bed", "request").all()
                )
                if not participants:
                    raise P04BaseException("Proposal contains no rotation participants.")

                # 2. Deadlock-Free Ordered Row-Locking Protocol (Section 3.7)
                # Collect and sort all affected Bed IDs in strictly ascending order
                all_bed_ids = set()
                all_request_ids = set()
                for p in participants:
                    all_bed_ids.add(p.from_bed_id)
                    all_bed_ids.add(p.to_bed_id)
                    all_request_ids.add(p.request_id)

                sorted_bed_ids = sorted(list(all_bed_ids), key=lambda x: str(x))
                sorted_req_ids = sorted(list(all_request_ids), key=lambda x: str(x))

                # Acquire exclusive row locks in total global order (Dijkstra's resource hierarchy)
                list(Bed.objects.filter(id__in=sorted_bed_ids).order_by("id").select_for_update())
                list(ExchangeRequest.objects.filter(id__in=sorted_req_ids).order_by("id").select_for_update())

                # 3. Precondition Verification: Verify current bed occupancy integrity
                now = timezone.now()
                for p in participants:
                    active_occ = BedOccupancy.objects.filter(
                        student=p.student,
                        bed=p.from_bed,
                        is_active=True
                    ).first()

                    if not active_occ:
                        # Concurrency conflict detected: bed occupancy state has drifted!
                        conflict_detected = True
                        conflict_student_name = p.student.username
                        conflict_bed_code = p.from_bed.bed_code
                        raise ConcurrencyConflictException(
                            f"Atomic swap aborted: Precondition failed for student '{conflict_student_name}'. "
                            f"Bed '{conflict_bed_code}' is no longer actively occupied by this participant. "
                            f"Proposal marked INVALIDATED_CONFLICT with zero partial mutations."
                        )

                # 4. State Mutation: Execute bed rotations atomically
                # Step A: Deactivate previous active occupancies
                for p in participants:
                    BedOccupancy.objects.filter(
                        student=p.student,
                        bed=p.from_bed,
                        is_active=True
                    ).update(is_active=False, vacated_at=now)

                # Step B: Create new active occupancies for destination beds
                for p in participants:
                    BedOccupancy.objects.create(
                        institution_id=proposal.institution_id,
                        bed=p.to_bed,
                        student=p.student,
                        is_active=True,
                        allocated_at=now
                    )

                # Step C: Transition all participating requests to COMPLETED
                for p in participants:
                    req = p.request
                    req.status = ExchangeRequestStatus.COMPLETED
                    req.save(update_fields=["status", "updated_at"])

                # Step D: Transition proposal status to EXECUTED
                proposal.status = ProposalStatus.EXECUTED
                proposal.save(update_fields=["status", "updated_at"])

                # Step E: Insert immutable TransferRecord rows
                created_records: List[TransferRecord] = []
                for p in participants:
                    record = TransferRecord.objects.create(
                        institution_id=proposal.institution_id,
                        proposal=proposal,
                        student=p.student,
                        old_bed=p.from_bed,
                        new_bed=p.to_bed,
                        transferred_at=now
                    )
                    created_records.append(record)

                AuditLogger.log_event(
                    action=AuditAction.SWAP_EXECUTED,
                    actor=None,
                    target_instance=proposal,
                    changes={"transferred_records_count": len(created_records), "cycle_length": proposal.cycle_length}
                )

        except ConcurrencyConflictException:
            # Atomic transaction rolled back cleanly. Now mark proposal INVALIDATED_CONFLICT in DB
            ExchangeProposal.objects.filter(id=proposal_id).update(
                status=ProposalStatus.INVALIDATED_CONFLICT,
                updated_at=timezone.now()
            )
            logger.warning(
                "Proposal #%s rolled back atomically and marked INVALIDATED_CONFLICT due to occupancy drift.",
                str(proposal_id)[:8]
            )
            raise

        # 5. Post-Commit: Asynchronously generate PDF transfer letters
        if auto_dispatch_pdf:
            for record in created_records:
                try:
                    # Dispatch to Celery worker (or synchronous fallback if Celery worker not running)
                    generate_transfer_pdf_task.delay(str(record.id))
                except Exception:
                    # Fallback to direct synchronous generation during tests or direct execution
                    generate_transfer_pdf_task(str(record.id))

        return proposal, created_records
