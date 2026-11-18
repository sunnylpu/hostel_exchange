from typing import Optional
from django.db import transaction
from django.utils import timezone
from apps.accounts.models import User
from apps.exchanges.models import (
    ExchangeProposal,
    ProposalStatus,
    ProposalParticipant,
    ParticipantDecision,
    ExchangeRequestStatus
)
from apps.analytics.services.audit_service import AuditLogger
from apps.analytics.models import AuditAction
from apps.core.exceptions import (
    P04BaseException,
    ProposalExpiredException,
    UnauthorizedParticipantException
)

class ProposalConsentService:
    """
    Implements Module M4 / FR-04: Time-Boxed All-or-Nothing Multi-Party Acceptance.
    Enforces that 100% of participants must unanimously accept prior to expiration.
    Any single decline or timeout immediately aborts the proposal and safely unlocks
    non-declining participant requests back to OPEN.
    """

    @classmethod
    def record_decision(
        cls,
        proposal_id: str,
        student: User,
        decision: str
    ) -> ExchangeProposal:
        decision_upper = decision.upper().strip()
        if decision_upper not in [ParticipantDecision.ACCEPT, ParticipantDecision.DECLINE]:
            raise P04BaseException(f"Invalid decision '{decision}'. Must be 'ACCEPT' or 'DECLINE'.")

        proposal = ExchangeProposal.objects.filter(id=proposal_id).first()
        if not proposal:
            raise P04BaseException("Exchange proposal not found.")

        # Check participant membership
        participant = proposal.participants.filter(student=student).first()
        if not participant:
            raise UnauthorizedParticipantException("Authenticated user is not a participant in this swap proposal.")

        # Check active voting state
        if proposal.status != ProposalStatus.PENDING_ACCEPTANCE:
            raise P04BaseException(f"Proposal is not accepting votes (Current status: {proposal.status}).")

        # Check time-box expiration
        if proposal.is_expired:
            with transaction.atomic():
                proposal.status = ProposalStatus.EXPIRED
                proposal.save(update_fields=["status", "updated_at"])
                for p in proposal.participants.select_related("request"):
                    p.request.status = ExchangeRequestStatus.OPEN
                    p.request.save(update_fields=["status", "updated_at"])
            raise ProposalExpiredException("This swap proposal has expired. Voting deadline has passed.")

        # Execute decision inside atomic transaction
        with transaction.atomic():
            if decision_upper == ParticipantDecision.DECLINE:
                # 1. Record participant decline
                participant.decision = ParticipantDecision.DECLINE
                participant.decided_at = timezone.now()
                participant.save(update_fields=["decision", "decided_at", "updated_at"])

                # 2. Mark proposal REJECTED_BY_PARTICIPANT
                proposal.status = ProposalStatus.REJECTED_BY_PARTICIPANT
                proposal.save(update_fields=["status", "updated_at"])

                # 3. Mark declining student's request WITHDRAWN per FR-04 (3.2.4.3)
                declining_req = participant.request
                declining_req.status = ExchangeRequestStatus.WITHDRAWN
                declining_req.save(update_fields=["status", "updated_at"])

                # 4. Safely unlock all other participants' requests back to OPEN
                other_participants = proposal.participants.exclude(id=participant.id).select_related("request")
                for p in other_participants:
                    p.request.status = ExchangeRequestStatus.OPEN
                    p.request.save(update_fields=["status", "updated_at"])

                AuditLogger.log_event(
                    action=AuditAction.STUDENT_DECLINED,
                    actor=student,
                    target_instance=proposal,
                    changes={"participant_id": str(participant.id)}
                )

            elif decision_upper == ParticipantDecision.ACCEPT:
                # 1. Record participant acceptance
                participant.decision = ParticipantDecision.ACCEPT
                participant.decided_at = timezone.now()
                participant.save(update_fields=["decision", "decided_at", "updated_at"])

                AuditLogger.log_event(
                    action=AuditAction.STUDENT_ACCEPTED,
                    actor=student,
                    target_instance=proposal,
                    changes={"participant_id": str(participant.id)}
                )

                # 2. Check for 100% Unanimous Consensus across all participants
                total_participants = proposal.participants.count()
                accepted_count = proposal.participants.filter(decision=ParticipantDecision.ACCEPT).count()

                if accepted_count == total_participants:
                    proposal.status = ProposalStatus.PENDING_WARDEN_APPROVAL
                    proposal.save(update_fields=["status", "updated_at"])

        return proposal
