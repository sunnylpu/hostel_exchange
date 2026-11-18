from django.db import models
from apps.core.models import TenantAwareModel
from apps.accounts.models import User

class ApprovalDecision(models.TextChoices):
    APPROVE = "APPROVE", "Approve Room Exchange"
    REJECT = "REJECT", "Reject Room Exchange"

class ApprovalRecord(TenantAwareModel):
    """
    Immutable administrative review record for approved or rejected swap proposals (FR-05).
    Captures authoritative warden signature and mandatory written remarks.
    """
    proposal = models.ForeignKey(
        "exchanges.ExchangeProposal",
        on_delete=models.CASCADE,
        related_name="approval_records"
    )
    approver = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="approvals_conducted"
    )
    decision = models.CharField(
        max_length=16,
        choices=ApprovalDecision.choices
    )
    remarks = models.TextField(
        help_text="Mandatory written remarks justifying the approval or rejection"
    )
    is_cross_hostel = models.BooleanField(
        default=False,
        help_text="True if beds spanned two or more hostels"
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        authority = "Cross-Hostel" if self.is_cross_hostel else "Intra-Hostel"
        return f"Approval #{str(self.id)[:8]} by {self.approver.username} [{self.decision}] ({authority})"
