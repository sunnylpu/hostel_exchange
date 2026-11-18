import logging
from celery import shared_task
from django.db import transaction
from django.utils import timezone
from apps.exchanges.models import (
    ExchangeProposal,
    ProposalStatus,
    ExchangeRequestStatus
)

logger = logging.getLogger(__name__)

@shared_task(name="apps.exchanges.tasks.sweep_expired_proposals")
def sweep_expired_proposals():
    """
    Celery Beat scheduled task executing every 60 seconds (FR-04 / Module M4).
    Queries persisted timestamps (expires_at <= now()) to safely expire unfinalized
    proposals and atomically unlock all participant requests back to OPEN.
    """
    now = timezone.now()
    expired_proposals = list(
        ExchangeProposal.objects.filter(
            status=ProposalStatus.PENDING_ACCEPTANCE,
            expires_at__lte=now
        ).prefetch_related("participants__request")
    )

    swept_count = 0
    for proposal in expired_proposals:
        try:
            with transaction.atomic():
                proposal.status = ProposalStatus.EXPIRED
                proposal.save(update_fields=["status", "updated_at"])

                for p in proposal.participants.all():
                    req = p.request
                    if req.status == ExchangeRequestStatus.LOCKED_IN_PROPOSAL:
                        req.status = ExchangeRequestStatus.OPEN
                        req.save(update_fields=["status", "updated_at"])

                swept_count += 1
                logger.info(
                    "Expired proposal #%s and safely unlocked %d participant requests.",
                    str(proposal.id)[:8], proposal.participants.count()
                )
        except Exception as exc:
            logger.error("Failed to sweep expired proposal #%s: %s", str(proposal.id)[:8], str(exc))

    return f"Successfully swept {swept_count} expired proposals at {now.isoformat()}."
