from typing import Optional, Dict, Any
import logging
from apps.accounts.models import User
from apps.analytics.models import AuditEntry, AuditAction

logger = logging.getLogger("p04.audit")

class AuditLogger:
    """
    Service for writing tamper-proof, append-only audit trail logs (Module M7 / FR-07).
    Enforces compliance with the Digital Personal Data Protection (DPDP) Act 2023 by
    sanitizing payloads to prevent storage of Personally Identifiable Information (PII).
    """

    REDACTED_KEYS = {"password", "token", "secret", "phone", "email", "phone_number"}

    @classmethod
    def sanitize_payload(cls, payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not payload or not isinstance(payload, dict):
            return {}

        sanitized = {}
        for k, v in payload.items():
            if any(sensitive in k.lower() for sensitive in cls.REDACTED_KEYS):
                sanitized[k] = "[REDACTED_DPDP_COMPLIANT]"
            elif isinstance(v, dict):
                sanitized[k] = cls.sanitize_payload(v)
            else:
                sanitized[k] = v
        return sanitized

    @classmethod
    def log_event(
        cls,
        action: str,
        actor: Optional[User],
        target_instance: Any,
        changes: Optional[Dict[str, Any]] = None,
        client_ip: Optional[str] = None
    ) -> AuditEntry:
        institution_id = getattr(
            target_instance, "institution_id",
            getattr(actor, "institution_id", "LPU_MAIN")
        )
        target_model = target_instance.__class__.__name__
        target_id = str(getattr(target_instance, "id", "UNKNOWN"))

        sanitized_changes = cls.sanitize_payload(changes)

        entry = AuditEntry.objects.create(
            institution_id=institution_id,
            actor=actor,
            action=action,
            target_model=target_model,
            target_id=target_id,
            changes_payload=sanitized_changes,
            client_ip=client_ip
        )

        actor_name = actor.username if actor else "SYSTEM"
        logger.info(
            "AUDIT_EVENT: action=%s actor=%s target=%s#%s inst=%s",
            action, actor_name, target_model, target_id[:8], institution_id
        )

        return entry
