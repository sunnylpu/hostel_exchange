from django.db import models
from apps.core.models import TenantAwareModel

class PolicyRule(TenantAwareModel):
    """
    Externalized policy configuration stored in the database.
    Editable via the Django Admin UI without requiring code redeployment.
    """
    name = models.CharField(max_length=64, default="DEFAULT_HOSTEL_POLICY")
    cooling_off_days = models.PositiveIntegerField(
        default=30,
        help_text="Minimum days between allocation/transfer and initiating a new exchange"
    )
    proposal_ttl_hours = models.PositiveIntegerField(
        default=48,
        help_text="Time-box for multi-party participant voting before proposal auto-expires"
    )
    max_chain_length = models.PositiveSmallIntegerField(
        default=5,
        help_text="Maximum cycle length allowed in graph search (2 to 5)"
    )
    allow_cross_gender = models.BooleanField(
        default=False,
        help_text="Enforces strict gender block segregation"
    )
    auto_expire_hours = models.PositiveIntegerField(
        default=720,  # 30 days
        help_text="Automatic expiration for un-matched OPEN requests"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution_id"],
                condition=models.Q(is_active=True),
                name="single_active_policy_per_institution"
            )
        ]

    def __str__(self):
        return (
            f"Policy [{self.institution_id}]: CoolingOff={self.cooling_off_days}d, "
            f"TTL={self.proposal_ttl_hours}h, MaxCycle={self.max_chain_length}"
        )
