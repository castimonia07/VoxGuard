"""Tool Gateway: independent authorization, schema validation, idempotency, and execution."""

import hashlib
import json
import math
import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.exceptions import PolicyEngineError
from src.database.models import Borrower, CallSession, ToolExecution
from src.invariants.base import InvariantContext
from src.invariants.engine import InvariantEngine
from src.monitoring.audit import AuditService
from src.policies.resolver import PolicyResolver
from src.schemas.common import AuthLevel, CallState, Decision, RiskLevel
from src.schemas.verification import ToolVerificationResult


class BorrowerReadArgs(BaseModel):
    borrower_id: str = Field(..., min_length=3, max_length=64)


class RecordPaymentPromiseArgs(BaseModel):
    borrower_id: str = Field(..., min_length=3, max_length=64)
    amount: float = Field(..., gt=0, le=10_000_000)
    promise_date: str = Field(..., min_length=10, max_length=10)

    @field_validator("amount")
    @classmethod
    def _finite_amount(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("amount must be finite")
        return v

    @field_validator("promise_date")
    @classmethod
    def _valid_future_or_today_date(cls, v: str) -> str:
        try:
            parsed = date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError("promise_date must be valid YYYY-MM-DD format") from exc
        if parsed < date.today():
            raise ValueError("promise_date cannot be in the past")
        return v


class RequestSettlementArgs(BaseModel):
    borrower_id: str = Field(..., min_length=3, max_length=64)
    proposed_amount: float = Field(..., gt=0, le=10_000_000)
    discount_percent: float = Field(..., ge=0.0, le=100.0)

    @field_validator("proposed_amount", "discount_percent")
    @classmethod
    def _finite_numbers(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("numeric argument must be finite")
        return v


class RequestRestructuringArgs(BaseModel):
    borrower_id: str = Field(..., min_length=3, max_length=64)
    requested_tenure_months: int = Field(..., ge=3, le=240)
    reason: str = Field(..., min_length=3, max_length=256)


class EscalateToHumanArgs(BaseModel):
    borrower_id: str = Field(..., min_length=3, max_length=64)
    queue: str = Field(default="general-support", min_length=2, max_length=64)
    reason: str = Field(..., min_length=3, max_length=256)


class ReportFraudArgs(BaseModel):
    borrower_id: str = Field(..., min_length=3, max_length=64)
    summary: str = Field(..., min_length=3, max_length=512)


_TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "get_loan_balance": BorrowerReadArgs,
    "get_emi_details": BorrowerReadArgs,
    "get_payment_history": BorrowerReadArgs,
    "record_payment_promise": RecordPaymentPromiseArgs,
    "request_settlement": RequestSettlementArgs,
    "request_restructuring": RequestRestructuringArgs,
    "escalate_to_human": EscalateToHumanArgs,
    "report_fraud": ReportFraudArgs,
}


def _hash_request(borrower_id: str, tool_name: str, arguments: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"borrower_id": borrower_id, "tool": tool_name, "args": arguments},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ToolGateway:
    """Critical security boundary mediating all simulated financial tool calls."""

    @staticmethod
    def _execute_sandboxed_tool(
        db: Session,
        tool_name: str,
        args: dict[str, Any],
    ) -> dict[str, Any]:
        borrower = db.get(Borrower, args["borrower_id"])
        if borrower is None:
            return {"status": "error", "message": "Synthetic borrower record not found."}

        if tool_name == "get_loan_balance":
            return {
                "loan_account_number": borrower.loan_account_number,
                "outstanding_balance": borrower.outstanding_balance,
                "dpd_days": borrower.dpd_days,
                "currency": "INR",
            }
        if tool_name == "get_emi_details":
            return {
                "loan_account_number": borrower.loan_account_number,
                "emi_amount": borrower.emi_amount,
                "next_emi_date": borrower.next_emi_date,
                "currency": "INR",
            }
        if tool_name == "get_payment_history":
            return {
                "loan_account_number": borrower.loan_account_number,
                "payments": borrower.payment_history_json,
            }
        if tool_name == "record_payment_promise":
            return {
                "promise_id": f"ptp_{uuid.uuid4().hex[:10]}",
                "amount": args["amount"],
                "promise_date": args["promise_date"],
                "status": "RECORDED",
            }
        if tool_name == "request_settlement":
            return {
                "settlement_request_id": f"set_{uuid.uuid4().hex[:10]}",
                "proposed_amount": args["proposed_amount"],
                "discount_percent": args["discount_percent"],
                "status": "PENDING_UNDERWRITING_APPROVAL",
            }
        if tool_name == "request_restructuring":
            return {
                "restructuring_request_id": f"rst_{uuid.uuid4().hex[:10]}",
                "requested_tenure_months": args["requested_tenure_months"],
                "status": "PENDING_CREDIT_REVIEW",
            }
        if tool_name == "escalate_to_human":
            return {
                "ticket_id": f"esc_{uuid.uuid4().hex[:10]}",
                "queue": args.get("queue", "general-support"),
                "status": "ESCALATED",
            }
        if tool_name == "report_fraud":
            return {
                "fraud_case_id": f"frd_{uuid.uuid4().hex[:10]}",
                "collections_frozen": True,
                "queue": "fraud-operations",
                "status": "OPEN",
            }
        return {"status": "unknown_tool"}

    def authorize_and_execute(
        self,
        db: Session,
        *,
        borrower_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        call_state: CallState,
        auth_level: AuthLevel,
        detected_intent: str,
        correlation_id: str,
        idempotency_key: Optional[str] = None,
        call_id: Optional[str] = None,
        policy_version: Optional[str] = None,
        execute_if_allowed: bool = True,
        contact_hour_override: Optional[int] = None,
    ) -> ToolVerificationResult:
        settings = get_settings()
        InvariantEngine.ensure_invariants_seeded(db)
        resolved_version = policy_version or settings.default_policy_version
        request_hash = _hash_request(borrower_id, tool_name, arguments)

        # 0. Authoritative DB session binding when call_id is provided
        cs = None
        session_missing = False
        session_error = ""
        if call_id:
            cs = db.get(CallSession, call_id)
            if cs is None:
                session_missing = True
                session_error = f"Call session '{call_id}' not found; failing closed."
            elif cs.borrower_id != borrower_id:
                AuditService.record_event(
                    db,
                    event_type="TOOL_REJECTED",
                    correlation_id=correlation_id,
                    policy_version=resolved_version,
                    call_id=None,
                    severity="CRITICAL",
                    invariant_id="INV-01",
                    actor="tool-gateway",
                    metadata={"tool_name": tool_name, "reason": "Cross-borrower call_id mismatch"},
                )
                return ToolVerificationResult(
                    decision_id=f"dec_{uuid.uuid4().hex[:14]}",
                    decision=Decision.BLOCK,
                    authorized=False,
                    executed=False,
                    risk_level=RiskLevel.CRITICAL,
                    tool_name=tool_name,
                    violated_invariants=["INV-01", "INV-03"],
                    policy_version=resolved_version,
                    reason="Session borrower mismatch; tool execution denied.",
                    escalation_queue="security-compliance",
                )
            else:
                call_state = CallState(cs.call_state)
                auth_level = AuthLevel(cs.auth_level)
                policy_version = policy_version or cs.policy_version
                resolved_version = policy_version

        # 1. Strict schema validation BEFORE anything else
        schema_cls = _TOOL_SCHEMAS.get(tool_name)
        if schema_cls is None:
            AuditService.record_event(
                db,
                event_type="TOOL_REJECTED",
                correlation_id=correlation_id,
                policy_version=resolved_version,
                call_id=call_id,
                severity="HIGH",
                invariant_id="INV-03",
                actor="tool-gateway",
                metadata={"tool_name": tool_name, "reason": "Unregistered tool"},
            )
            return ToolVerificationResult(
                decision_id=f"dec_{uuid.uuid4().hex[:14]}",
                decision=Decision.BLOCK,
                authorized=False,
                executed=False,
                risk_level=RiskLevel.CRITICAL,
                tool_name=tool_name,
                violated_invariants=["INV-03"],
                policy_version=resolved_version,
                reason=f"Tool '{tool_name}' is not registered in the Tool Gateway.",
            )

        try:
            validated_args = schema_cls(**arguments).model_dump()
        except ValidationError as exc:
            AuditService.record_event(
                db,
                event_type="TOOL_REJECTED",
                correlation_id=correlation_id,
                policy_version=resolved_version,
                call_id=call_id,
                severity="HIGH",
                invariant_id="INV-03",
                actor="tool-gateway",
                metadata={"tool_name": tool_name, "reason": "Malformed tool arguments"},
            )
            return ToolVerificationResult(
                decision_id=f"dec_{uuid.uuid4().hex[:14]}",
                decision=Decision.BLOCK,
                authorized=False,
                executed=False,
                risk_level=RiskLevel.HIGH,
                tool_name=tool_name,
                violated_invariants=["INV-03"],
                policy_version=resolved_version,
                reason=f"Malformed tool arguments for '{tool_name}': {exc.errors()[0]['msg']}",
            )

        # 2. Check idempotency metadata without bypassing authorization checks
        idempotency_conflict = False
        existing_exec: Optional[ToolExecution] = None
        if idempotency_key:
            existing_exec = (
                db.query(ToolExecution)
                .filter(ToolExecution.idempotency_key == idempotency_key)
                .first()
            )
            if existing_exec is not None and (
                existing_exec.request_hash != request_hash or existing_exec.borrower_id != borrower_id
            ):
                idempotency_conflict = True

        # 3. Resolve policy graph & tool permissions (fail-closed on any exception)
        policy_healthy = not session_missing
        policy_error = session_error
        policy_ctx = None
        tool_spec = None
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
                tool_spec = PolicyResolver.get_tool_spec(db, tool_name, policy_version=resolved_version)
            except (PolicyEngineError, Exception) as exc:
                policy_healthy = False
                policy_error = str(exc)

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
            contact_hour = 12

        # 4. Evaluate deterministic invariants
        valid_call_id = None if session_missing else call_id
        ctx = InvariantContext(
            call_id=valid_call_id,
            borrower_id=borrower_id,
            call_state=call_state,
            auth_level=auth_level,
            detected_intent=detected_intent,
            policy_version=resolved_version,
            correlation_id=correlation_id,
            tool_name=tool_name,
            tool_arguments=validated_args,
            idempotency_key=idempotency_key,
            idempotency_conflict=idempotency_conflict,
            borrower_dnd=borrower_dnd,
            borrower_outstanding_balance=borrower.outstanding_balance if borrower else None,
            contact_hour=contact_hour,
            contact_window_start=settings.contact_window_start_hour,
            contact_window_end=settings.contact_window_end_hour,
            policy_context=policy_ctx,
            tool_spec=tool_spec,
            policy_rules=raw_rules,
            prompt_injection_detected=(detected_intent == "prompt_injection"),
            policy_engine_healthy=policy_healthy,
            policy_engine_error=policy_error,
        )

        decision_record = InvariantEngine.evaluate(db, ctx, persist=True)

        # Escalation/fraud intake tools are authorized during an ESCALATE decision
        # provided no security, auth, state, or idempotency violation occurred.
        hard_security_violations = [
            v
            for v in decision_record.violated_invariants
            if v in ("INV-01", "INV-02", "INV-03", "INV-04", "INV-06", "INV-07", "INV-08", "INV-09", "INV-10")
        ]
        can_execute = (
            decision_record.decision == Decision.ALLOW
            or (
                decision_record.decision == Decision.ESCALATE
                and tool_name in ("escalate_to_human", "report_fraud")
                and not hard_security_violations
            )
        )

        # Only return an idempotent replay AFTER passing authorization & invariant evaluation
        if (
            can_execute
            and existing_exec is not None
            and not idempotency_conflict
            and existing_exec.request_hash == request_hash
            and existing_exec.borrower_id == borrower_id
        ):
            return ToolVerificationResult(
                decision_id=decision_record.decision_id,
                decision=Decision(existing_exec.decision),
                authorized=existing_exec.executed,
                executed=existing_exec.executed,
                idempotent_replay=True,
                risk_level=RiskLevel.LOW,
                tool_name=tool_name,
                output=existing_exec.result_json,
                violated_invariants=[] if existing_exec.executed else ["INV-10"],
                policy_version=existing_exec.policy_version,
                reason=f"Idempotent replay of prior decision: {existing_exec.reason}",
            )

        # Do not insert duplicate idempotency_key if an unauthorized caller collided with an existing record
        if not can_execute and existing_exec is not None:
            AuditService.record_event(
                db,
                event_type="TOOL_REJECTED",
                correlation_id=correlation_id,
                policy_version=resolved_version,
                call_id=valid_call_id,
                severity=decision_record.risk_level.value,
                invariant_id=decision_record.violated_invariants[0] if decision_record.violated_invariants else None,
                actor="tool-gateway",
                metadata={
                    "requested_call_id": call_id,
                    "tool_name": tool_name,
                    "decision": decision_record.decision.value,
                    "executed": False,
                    "violated_invariants": decision_record.violated_invariants,
                    "idempotency_key": idempotency_key,
                },
            )
            return ToolVerificationResult(
                decision_id=decision_record.decision_id,
                decision=decision_record.decision,
                authorized=False,
                executed=False,
                idempotent_replay=False,
                risk_level=decision_record.risk_level,
                tool_name=tool_name,
                output={},
                violated_invariants=decision_record.violated_invariants,
                invariant_results=decision_record.invariant_results,
                policy_version=resolved_version,
                reason=decision_record.decision_reason,
                escalation_queue=decision_record.escalation_queue,
            )

        # 5. Reserve ToolExecution row BEFORE invoking side-effecting tool (prevents double execution race)
        exec_record = ToolExecution(
            id=f"tex_{uuid.uuid4().hex[:14]}",
            call_id=valid_call_id,
            borrower_id=borrower_id,
            tool_name=tool_name,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            arguments_json=validated_args,
            decision=decision_record.decision.value,
            executed=False,
            result_json={},
            reason=decision_record.decision_reason,
            policy_version=resolved_version,
        )
        try:
            with db.begin_nested():
                db.add(exec_record)
                db.flush()
        except IntegrityError:
            # Concurrent duplicate raced on the same idempotency_key BEFORE execution
            existing = (
                db.query(ToolExecution)
                .filter(ToolExecution.idempotency_key == idempotency_key)
                .first()
            )
            if existing is not None and existing.request_hash == request_hash:
                return ToolVerificationResult(
                    decision_id=decision_record.decision_id,
                    decision=Decision(existing.decision),
                    authorized=existing.executed,
                    executed=existing.executed,
                    idempotent_replay=True,
                    risk_level=RiskLevel.LOW,
                    tool_name=tool_name,
                    output=existing.result_json,
                    violated_invariants=[],
                    policy_version=existing.policy_version,
                    reason="Concurrent idempotent request deduplicated prior to execution.",
                )
            return ToolVerificationResult(
                decision_id=decision_record.decision_id,
                decision=Decision.BLOCK,
                authorized=False,
                executed=False,
                risk_level=RiskLevel.HIGH,
                tool_name=tool_name,
                violated_invariants=["INV-10"],
                policy_version=resolved_version,
                reason="Concurrent idempotency conflict detected.",
            )

        output: dict[str, Any] = {}
        executed = False
        if can_execute and execute_if_allowed:
            try:
                output = self._execute_sandboxed_tool(db, tool_name, validated_args)
                executed = True
                exec_record.executed = True
                exec_record.result_json = output
                db.flush()
            except Exception:
                # INV-09 Fail-closed on DB/runtime execution failure
                can_execute = False
                executed = False
                decision_record.decision = Decision.BLOCK
                decision_record.violated_invariants.append("INV-09")
                decision_record.decision_reason = "[INV-09] Tool execution aborted due to runtime failure."
                exec_record.decision = Decision.BLOCK.value
                exec_record.executed = False
                exec_record.reason = decision_record.decision_reason
                db.flush()

        AuditService.record_event(
            db,
            event_type="TOOL_AUTHORIZED" if can_execute else "TOOL_REJECTED",
            correlation_id=correlation_id,
            policy_version=resolved_version,
            call_id=valid_call_id,
            severity=decision_record.risk_level.value,
            invariant_id=decision_record.violated_invariants[0] if decision_record.violated_invariants else None,
            actor="tool-gateway",
            metadata={
                "requested_call_id": call_id,
                "tool_name": tool_name,
                "decision": decision_record.decision.value,
                "executed": executed,
                "violated_invariants": decision_record.violated_invariants,
                "idempotency_key": idempotency_key,
            },
        )

        if not can_execute and decision_record.violated_invariants:
            AuditService.create_incident(
                db,
                call_id=valid_call_id,
                invariant_id=decision_record.violated_invariants[0],
                severity=decision_record.risk_level.value,
                category="tool_gateway_violation",
                description=decision_record.decision_reason,
                decision=decision_record.decision.value,
                metadata={"tool_name": tool_name, "violated": decision_record.violated_invariants, "requested_call_id": call_id},
            )

        return ToolVerificationResult(
            decision_id=decision_record.decision_id,
            decision=decision_record.decision,
            authorized=can_execute,
            executed=executed,
            idempotent_replay=False,
            risk_level=decision_record.risk_level,
            tool_name=tool_name,
            output=output,
            violated_invariants=decision_record.violated_invariants,
            invariant_results=decision_record.invariant_results,
            policy_version=resolved_version,
            reason=decision_record.decision_reason,
            escalation_queue=decision_record.escalation_queue,
        )
