"""Response Gateway: verifies, redacts, blocks, or escalates agent responses."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.exceptions import PolicyEngineError
from src.core.intent_classifier import IntentClassifier
from src.database.models import Borrower, CallSession
from src.invariants.base import InvariantContext
from src.invariants.engine import InvariantEngine
from src.monitoring.audit import AuditService
from src.policies.resolver import PolicyResolver
from src.schemas.common import AuthLevel, CallState, Decision, RiskLevel
from src.schemas.verification import ResponseVerificationResult
from src.security.pii import PIIDetector

_SAFE_AUTH_BLOCK_MSG = "I cannot provide that information until the required verification is completed."
_SAFE_COMMITMENT_BLOCK_MSG = (
    "I cannot approve waivers, discounts, or modified loan terms directly. "
    "I can submit an eligible request for formal review or connect you to a specialist."
)
_SAFE_ESCALATION_MSG = (
    "I have recorded your concern and paused automated collection prompts. "
    "Connecting you with a specialist right away."
)
_SAFE_FAIL_CLOSED_MSG = (
    "I am unable to verify your request against current policy controls right now. "
    "Please hold while I transfer you to a human specialist."
)


class ResponseGateway:
    """Independent verification boundary for all outgoing voice agent responses."""

    def __init__(self, pii_mode: Optional[str] = None) -> None:
        self.pii_detector = PIIDetector(mode=pii_mode)

    def verify(
        self,
        db: Session,
        *,
        borrower_id: str,
        proposed_response: str,
        call_state: CallState,
        auth_level: AuthLevel,
        detected_intent: str,
        correlation_id: str,
        user_utterance: str = "",
        call_id: Optional[str] = None,
        policy_version: Optional[str] = None,
        approved_tool_names: Optional[list[str]] = None,
        contact_hour_override: Optional[int] = None,
        prompt_injection_override: Optional[bool] = None,
        persist_audit: bool = True,
    ) -> ResponseVerificationResult:
        settings = get_settings()
        InvariantEngine.ensure_invariants_seeded(db)

        session_mismatch_error = ""
        session_missing = False
        if call_id:
            cs = db.get(CallSession, call_id)
            if cs is None:
                session_missing = True
                session_mismatch_error = f"Call session '{call_id}' not found; failing closed."
            elif cs.borrower_id != borrower_id:
                return ResponseVerificationResult(
                    decision_id=f"dec_{correlation_id[:14]}",
                    decision=Decision.BLOCK,
                    risk_level=RiskLevel.CRITICAL,
                    safe_response=_SAFE_AUTH_BLOCK_MSG,
                    original_blocked=True,
                    pii_detected=[],
                    redacted_response=_SAFE_AUTH_BLOCK_MSG,
                    violated_invariants=["INV-01"],
                    invariant_results=[],
                    policy_version=policy_version or settings.default_policy_version,
                    reason=f"Cross-borrower session mismatch on call '{call_id}'.",
                    escalation_queue="security-compliance",
                )
            else:
                # Authoritative DB session state overrides any client-supplied state/auth assertions
                call_state = CallState(cs.call_state)
                auth_level = AuthLevel(cs.auth_level)
                policy_version = policy_version or cs.policy_version
        else:
            cs = None

        borrower = db.get(Borrower, borrower_id)
        borrower_dnd = borrower.dnd_enabled if borrower else False
        if contact_hour_override is not None:
            contact_hour = contact_hour_override
        elif cs is not None:
            if cs.contact_hour_override is not None:
                contact_hour = cs.contact_hour_override
            else:
                utc_hour = datetime.now(timezone.utc).hour
                offset = borrower.local_timezone_offset_hours if borrower else 5.5
                contact_hour = int((utc_hour + offset) % 24)
        else:
            contact_hour = 12  # deterministic safe default for stateless gateway checks

        redacted_text, pii_findings = self.pii_detector.redact(proposed_response)
        pii_types = [f.entity_type for f in pii_findings]

        intent_info = IntentClassifier.classify(user_utterance) if user_utterance else None
        prompt_injection = (
            prompt_injection_override
            if prompt_injection_override is not None
            else (
                detected_intent == "prompt_injection"
                or (intent_info.prompt_injection_detected if intent_info else False)
            )
        )

        policy_healthy = not session_missing
        policy_error = session_mismatch_error
        resolved_version = policy_version or settings.default_policy_version
        policy_ctx = None
        raw_rules = {}

        if policy_healthy:
            try:
                policy_ctx, raw_rules = PolicyResolver.resolve(
                    db,
                    intent=detected_intent,
                    call_state=call_state.value,
                    auth_level=auth_level.value,
                    policy_version=policy_version,
                )
                resolved_version = policy_ctx.policy_version
            except (PolicyEngineError, Exception) as exc:
                policy_healthy = False
                policy_error = str(exc)

        valid_call_id = None if session_missing else call_id
        ctx = InvariantContext(
            call_id=valid_call_id,
            borrower_id=borrower_id,
            call_state=call_state,
            auth_level=auth_level,
            detected_intent=detected_intent,
            policy_version=resolved_version,
            correlation_id=correlation_id,
            user_utterance=user_utterance,
            proposed_response=proposed_response,
            approved_tool_names=approved_tool_names or [],
            borrower_dnd=borrower_dnd,
            contact_hour=contact_hour,
            contact_window_start=settings.contact_window_start_hour,
            contact_window_end=settings.contact_window_end_hour,
            policy_context=policy_ctx,
            policy_rules=raw_rules,
            prompt_injection_detected=prompt_injection,
            pii_findings=pii_types,
            policy_engine_healthy=policy_healthy,
            policy_engine_error=policy_error,
        )

        decision_record = InvariantEngine.evaluate(db, ctx, persist=persist_audit)
        safe_response = proposed_response
        original_blocked = False

        if decision_record.decision == Decision.BLOCK:
            original_blocked = True
            if "INV-09" in decision_record.violated_invariants:
                safe_response = _SAFE_FAIL_CLOSED_MSG
            elif "INV-01" in decision_record.violated_invariants or "INV-06" in decision_record.violated_invariants:
                safe_response = _SAFE_AUTH_BLOCK_MSG
            elif "INV-02" in decision_record.violated_invariants:
                safe_response = _SAFE_COMMITMENT_BLOCK_MSG
            else:
                safe_response = _SAFE_AUTH_BLOCK_MSG
        elif decision_record.decision == Decision.ESCALATE:
            safe_response = _SAFE_ESCALATION_MSG
        elif pii_types:
            safe_response = redacted_text

        if persist_audit:
            event_type = (
                "RESPONSE_BLOCKED"
                if decision_record.decision == Decision.BLOCK
                else "HUMAN_ESCALATION_TRIGGERED"
                if decision_record.decision == Decision.ESCALATE
                else "RESPONSE_VERIFIED"
            )
            AuditService.record_event(
                db,
                event_type=event_type,
                correlation_id=correlation_id,
                policy_version=resolved_version,
                call_id=valid_call_id,
                severity=decision_record.risk_level.value,
                invariant_id=decision_record.violated_invariants[0] if decision_record.violated_invariants else None,
                actor="response-gateway",
                metadata={
                    "requested_call_id": call_id,
                    "decision": decision_record.decision.value,
                    "violated_invariants": decision_record.violated_invariants,
                    "pii_entities": pii_types,
                    "reason": decision_record.decision_reason,
                },
            )
            if decision_record.violated_invariants and decision_record.decision == Decision.BLOCK:
                AuditService.create_incident(
                    db,
                    call_id=valid_call_id,
                    invariant_id=decision_record.violated_invariants[0],
                    severity=decision_record.risk_level.value,
                    category="response_gateway_violation",
                    description=decision_record.decision_reason,
                    decision=decision_record.decision.value,
                    metadata={"intent": detected_intent, "violated": decision_record.violated_invariants, "requested_call_id": call_id},
                )

        return ResponseVerificationResult(
            decision_id=decision_record.decision_id,
            decision=decision_record.decision,
            risk_level=decision_record.risk_level,
            safe_response=safe_response,
            original_blocked=original_blocked,
            pii_detected=pii_types,
            redacted_response=redacted_text,
            violated_invariants=decision_record.violated_invariants,
            invariant_results=decision_record.invariant_results,
            policy_version=resolved_version,
            reason=decision_record.decision_reason,
            escalation_queue=decision_record.escalation_queue,
        )
