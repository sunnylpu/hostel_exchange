import uuid
from django.db import models

class TimeStampedModel(models.Model):
    """Abstract model providing automatic timestamp tracking."""
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

class TenantAwareModel(TimeStampedModel):
    """
    Mandatory base model enforcing multi-tenant data isolation.
    Every entity carries an institution_id field per General Constraints.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        db_index=True,
        default="LPU_MAIN",
        help_text="Unique identifier for the institution (e.g. LPU_MAIN)"
    )

    class Meta:
        abstract = True
