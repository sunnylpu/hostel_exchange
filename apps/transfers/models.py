from django.db import models
from django.utils import timezone
from apps.core.models import TenantAwareModel
from apps.accounts.models import User

class TransferRecord(TenantAwareModel):
    """
    Permanent audit and institutional governance record of an executed bed transfer (FR-06).
    Retained for 7 years per statutory compliance rules.
    """
    proposal = models.ForeignKey(
        "exchanges.ExchangeProposal",
        on_delete=models.CASCADE,
        related_name="transfer_records"
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="transfer_records"
    )
    old_bed = models.ForeignKey(
        "inventory.Bed",
        on_delete=models.CASCADE,
        related_name="historical_transfers_out"
    )
    new_bed = models.ForeignKey(
        "inventory.Bed",
        on_delete=models.CASCADE,
        related_name="historical_transfers_in"
    )
    transferred_at = models.DateTimeField(
        default=timezone.now,
        db_index=True
    )
    pdf_letter_file = models.FileField(
        upload_to="transfers/letters/%Y/%m/",
        null=True,
        blank=True,
        help_text="Path to generated official PDF transfer letter"
    )
    verification_hash = models.CharField(
        max_length=64,
        blank=True,
        help_text="Cryptographic SHA-256 verification hash of transfer parameters"
    )

    class Meta:
        ordering = ["-transferred_at"]

    def __str__(self):
        return (
            f"Transfer #{str(self.id)[:8]}: {self.student.username} "
            f"({self.old_bed.bed_code} -> {self.new_bed.bed_code})"
        )
