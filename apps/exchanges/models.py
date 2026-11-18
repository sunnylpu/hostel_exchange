from django.db import models
from django.utils import timezone
from apps.core.models import TenantAwareModel
from apps.accounts.models import User

class ExchangeRequestStatus(models.TextChoices):
    OPEN = "OPEN", "Open for Matching"
    LOCKED_IN_PROPOSAL = "LOCKED_IN_PROPOSAL", "Locked in Active Proposal"
    COMPLETED = "COMPLETED", "Successfully Swapped"
    WITHDRAWN = "WITHDRAWN", "Withdrawn by Student"
    EXPIRED = "EXPIRED", "Expired by System Sweeper"
    CANCELLED_ADMIN = "CANCELLED_ADMIN", "Cancelled by Hostel Administration"

class ReasonCategory(models.TextChoices):
    MEDICAL = "MEDICAL", "Medical / Health Condition"
    ACADEMIC = "ACADEMIC", "Academic / Study Schedule"
    ROOMMATE_CONFLICT = "ROOMMATE_CONFLICT", "Roommate Compatibility"
    FINANCIAL = "FINANCIAL", "Financial / Room Tier Adjustment"
    PERSONAL = "PERSONAL", "Personal / Family Grounds"
    OTHER = "OTHER", "Other Institutional Reason"

class ExchangeRequest(TenantAwareModel):
    """
    Core intake model for student room exchange requests (Module M1 / FR-01).
    Enforces that a student can have at most one active (OPEN or LOCKED_IN_PROPOSAL)
    request at any given time.
    """
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="exchange_requests"
    )
    current_bed = models.ForeignKey(
        "inventory.Bed",
        on_delete=models.CASCADE,
        related_name="outbound_exchange_requests"
    )
    target_hostel_ids = models.JSONField(
        default=list,
        blank=True,
        help_text="Target hostel UUID strings or codes (empty for any hostel)"
    )
    target_room_types = models.JSONField(
        default=list,
        blank=True,
        help_text="Target RoomCategory codes (empty for any category)"
    )
    specific_target_room = models.ForeignKey(
        "inventory.Room",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="direct_exchange_requests",
        help_text="Optional specific room requested"
    )
    reason_category = models.CharField(
        max_length=32,
        choices=ReasonCategory.choices,
        default=ReasonCategory.PERSONAL
    )
    notes = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=32,
        choices=ExchangeRequestStatus.choices,
        default=ExchangeRequestStatus.OPEN,
        db_index=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution_id", "student"],
                condition=models.Q(status__in=[
                    ExchangeRequestStatus.OPEN,
                    ExchangeRequestStatus.LOCKED_IN_PROPOSAL
                ]),
                name="unique_active_exchange_request_per_student"
            )
        ]
        ordering = ["created_at"]

    def __str__(self):
        return f"Request #{str(self.id)[:8]} by {self.student.username} [{self.get_status_display()}]"

    @property
    def is_modifiable(self):
        """Modifications and withdrawals are permitted strictly while status == OPEN."""
        return self.status == ExchangeRequestStatus.OPEN


class ProposalStatus(models.TextChoices):
    PENDING_ACCEPTANCE = "PENDING_ACCEPTANCE", "Pending Participant Voting"
    PENDING_WARDEN_APPROVAL = "PENDING_WARDEN_APPROVAL", "Unanimously Accepted - Pending Warden Approval"
    APPROVED = "APPROVED", "Approved by Warden Authority"
    REJECTED_BY_PARTICIPANT = "REJECTED_BY_PARTICIPANT", "Rejected by a Participant"
    REJECTED_BY_AUTHORITY = "REJECTED_BY_AUTHORITY", "Rejected by Warden Authority"
    EXPIRED = "EXPIRED", "Expired Before Consensus"
    EXECUTED = "EXECUTED", "Atomically Executed"
    INVALIDATED_CONFLICT = "INVALIDATED_CONFLICT", "Invalidated due to Concurrent Conflict"


class ExchangeProposal(TenantAwareModel):
    """
    Detected directed cycle proposal grouping 2 to 5 participants (Module M3/M4).
    """
    cycle_length = models.PositiveSmallIntegerField(
        help_text="Length of rotation cycle (2 for direct swap, 3 to 5 for rotation chain)"
    )
    status = models.CharField(
        max_length=32,
        choices=ProposalStatus.choices,
        default=ProposalStatus.PENDING_ACCEPTANCE,
        db_index=True
    )
    score = models.FloatField(
        default=0.0,
        help_text="Ranking heuristic score (Match Quality + FIFO Age - Length Penalty)"
    )
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-score", "created_at"]

    def __str__(self):
        return f"Proposal #{str(self.id)[:8]} (Length {self.cycle_length}) [{self.get_status_display()}]"

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at


class ParticipantDecision(models.TextChoices):
    PENDING = "PENDING", "Pending Decision"
    ACCEPT = "ACCEPT", "Accepted Swap"
    DECLINE = "DECLINE", "Declined Swap"


class ProposalParticipant(TenantAwareModel):
    """
    Participant in a detected swap cycle with defined from_bed and to_bed rotation.
    """
    proposal = models.ForeignKey(
        ExchangeProposal,
        on_delete=models.CASCADE,
        related_name="participants"
    )
    request = models.ForeignKey(
        ExchangeRequest,
        on_delete=models.CASCADE,
        related_name="proposal_involvements"
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="proposal_participations"
    )
    from_bed = models.ForeignKey(
        "inventory.Bed",
        on_delete=models.CASCADE,
        related_name="proposal_transfers_out"
    )
    to_bed = models.ForeignKey(
        "inventory.Bed",
        on_delete=models.CASCADE,
        related_name="proposal_transfers_in"
    )
    rotation_order = models.PositiveSmallIntegerField(
        help_text="Order in the directed rotation cycle (1 to cycle_length)"
    )
    decision = models.CharField(
        max_length=16,
        choices=ParticipantDecision.choices,
        default=ParticipantDecision.PENDING
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["proposal", "rotation_order"],
                name="unique_rotation_order_per_proposal"
            ),
            models.UniqueConstraint(
                fields=["proposal", "student"],
                name="unique_student_per_proposal"
            )
        ]
        ordering = ["rotation_order"]

    def __str__(self):
        return (
            f"Participant #{self.rotation_order}: {self.student.username} "
            f"({self.from_bed.bed_code} -> {self.to_bed.bed_code}) [{self.decision}]"
        )
