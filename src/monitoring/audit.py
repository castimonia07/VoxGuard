"""Append-only AuditLog, CallEvent, and Incident persistence."""

import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from src.database.models import AuditLog, CallEvent, Incident
from src.monitoring.telemetry import logger
from src.security.redaction import redact_dict


class AuditService:
    """Writes immutable audit records and call events with PII redaction."""

    @staticmethod
    def record_event(
        db: Session,
        *,
        event_type: str,
        correlation_id: str,
        policy_version: str,
        call_id: Optional[str] = None,
        severity: str = "INFO",
        invariant_id: Optional[str] = None,
        actor: str = "voxguard-engine",
        metadata: Optional[dict[str, Any]] = None,
        write_call_event: bool = True,
    ) -> AuditLog:
        safe_meta = redact_dict(metadata or {})

        audit_entry = AuditLog(
            id=f"aud_{uuid.uuid4().hex[:16]}",
            call_id=call_id,
            correlation_id=correlation_id,
            event_type=event_type,
            severity=severity,
            policy_version=policy_version,
            invariant_id=invariant_id,
            actor=actor,
            redacted_metadata_json=safe_meta,
        )
        db.add(audit_entry)

        if write_call_event and call_id is not None:
            call_event = CallEvent(
                id=f"evt_{uuid.uuid4().hex[:16]}",
                call_id=call_id,
                correlation_id=correlation_id,
                event_type=event_type,
                severity=severity,
                policy_version=policy_version,
                invariant_id=invariant_id,
                payload_json=safe_meta,
            )
            db.add(call_event)

        db.flush()
        logger.info(
            event_type,
            call_id=call_id,
            correlation_id=correlation_id,
            severity=severity,
            invariant_id=invariant_id,
            policy_version=policy_version,
        )
        return audit_entry

    @staticmethod
    def create_incident(
        db: Session,
        *,
        call_id: Optional[str],
        invariant_id: str,
        severity: str,
        category: str,
        description: str,
        decision: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Incident:
        safe_meta = redact_dict(metadata or {})
        incident = Incident(
            id=f"inc_{uuid.uuid4().hex[:12]}",
            call_id=call_id,
            invariant_id=invariant_id,
            severity=severity,
            category=category,
            description=description,
            resolution_status="OPEN",
            decision=decision,
            metadata_json=safe_meta,
        )
        db.add(incident)
        db.flush()
        return incident
