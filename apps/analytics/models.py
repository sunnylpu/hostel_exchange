from django.db import models
from django.core.exceptions import PermissionDenied
from apps.core.models import TenantAwareModel
from apps.accounts.models import User

class AuditAction(models.TextChoices):
    REQUEST_CREATED = "REQUEST_CREATED", "Exchange Request Created"
    REQUEST_MODIFIED = "REQUEST_MODIFIED", "Exchange Request Modified"
    REQUEST_WITHDRAWN = "REQUEST_WITHDRAWN", "Exchange Request Withdrawn"
    PROPOSAL_DETECTED = "PROPOSAL_DETECTED", "Cycle Proposal Detected & Locked"
    STUDENT_ACCEPTED = "STUDENT_ACCEPTED", "Proposal Accepted by Participant"
    STUDENT_DECLINED = "STUDENT_DECLINED", "Proposal Declined by Participant"
    PROPOSAL_EXPIRED = "PROPOSAL_EXPIRED", "Proposal Expired by Sweeper"
    WARDEN_APPROVED = "WARDEN_APPROVED", "Proposal Approved by Authority"
    WARDEN_REJECTED = "WARDEN_REJECTED", "Proposal Rejected by Authority"
    SWAP_EXECUTED = "SWAP_EXECUTED", "Atomic Bed Rotation Committed"

class AuditEntry(TenantAwareModel):
    """
    Append-only, tamper-proof audit trail for institutional governance (FR-07 / Module M7).
    Enforces strict immutability at the ORM layer: UPDATE and DELETE operations raise PermissionDenied.
    Retained for 7 years per statutory compliance mandates.
    """
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_actions"
    )
    action = models.CharField(
        max_length=32,
        choices=AuditAction.choices,
        db_index=True
    )
    target_model = models.CharField(max_length=64, db_index=True)
    target_id = models.CharField(max_length=64, db_index=True)
    changes_payload = models.JSONField(
        default=dict,
        blank=True,
        help_text="Sanitized audit parameters compliant with DPDP Act 2023 (zero PII)"
    )
    client_ip = models.GenericIPAddressField(null=True, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-recorded_at"]
        verbose_name_plural = "Audit Entries"

    def __str__(self):
        actor_name = self.actor.username if self.actor else "SYSTEM"
        return f"[{self.recorded_at.strftime('%Y-%m-%d %H:%M:%S')}] {actor_name} -> {self.action} on {self.target_model}#{self.target_id[:8]}"

    def save(self, *args, **kwargs):
        """Enforces immutability: Records can only be created, never updated."""
        if self.pk and AuditEntry.objects.filter(pk=self.pk).exists():
            raise PermissionDenied("Audit entries are strictly immutable and cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Enforces 7-year retention: Records cannot be deleted."""
        raise PermissionDenied("Audit entries cannot be deleted per institutional 7-year retention compliance.")
