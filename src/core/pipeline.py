"""End-to-end VoxGuard verification pipeline orchestrating state, gateways, and audit."""

import uuid
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.core.exceptions import ConcurrencyConflictError, InvalidStateTransitionError, ResourceNotFoundError
from src.core.intent_classifier import IntentClassifier
from src.core.llm_provider import get_llm_provider
from src.database.models import Borrower, CallSession, Conversation
from src.gateways.response_gateway import ResponseGateway
from src.gateways.tool_gateway import ToolGateway
from src.monitoring.audit import AuditService
from src.monitoring.telemetry import trace_span
from src.schemas.calls import SubmitTurnRequest, TurnResultResponse
from src.schemas.common import AuthLevel, CallState, Decision, InvariantResultSchema, RiskLevel
from src.state.machine import RESTRICTED_COLLECTION_STATES, CallStateManager


class VerificationPipeline:
    """Coordinates intent classification, auth progression, tool gateway, and response gateway."""

    def __init__(self) -> None:
        self.response_gateway = ResponseGateway()
        self.tool_gateway = ToolGateway()

    def process_turn(
        self,
        db: Session,
        call_id: str,
        req: SubmitTurnRequest,
        correlation_id: str,
    ) -> TurnResultResponse:
        with trace_span("voxguard.process_turn", {"call_id": call_id, "correlation_id": correlation_id}):
            # Lock CallSession row for update (prevents concurrent turn TOCTOU races on Postgres)
            session = (
                db.query(CallSession)
                .filter(CallSession.id == call_id)
                .with_for_update()
                .first()
            )
            if session is None:
                raise ResourceNotFoundError(f"Call session '{call_id}' not found.")

            if req.expected_version is not None and session.version != req.expected_version:
                raise ConcurrencyConflictError(
                    f"Concurrent update conflict on call {call_id} (expected version {req.expected_version}, current {session.version})"
                )

            borrower = db.get(Borrower, session.borrower_id)
            if borrower is None:
                raise ResourceNotFoundError(f"Borrower '{session.borrower_id}' not found.")

            current_state = CallState(session.call_state)
            if current_state == CallState.TERMINATED:
                raise InvalidStateTransitionError("Cannot process turns on a TERMINATED call session.")

            # Atomic turn_index under session lock
            max_turn = (
                db.query(func.max(Conversation.turn_index))
                .filter(Conversation.call_id == call_id)
                .scalar()
            )
            turn_index = (max_turn or 0) + 1

            # Classify borrower intent & prompt injection BEFORE any auth progression
            intent_res = IntentClassifier.classify(req.borrower_utterance)
            AuditService.record_event(
                db,
                event_type="INTENT_CLASSIFIED",
                correlation_id=correlation_id,
                policy_version=session.policy_version,
                call_id=call_id,
                severity="HIGH" if intent_res.prompt_injection_detected else "INFO",
                metadata={
                    "intent": intent_res.intent,
                    "confidence": intent_res.confidence,
                    "prompt_injection": intent_res.prompt_injection_detected,
                },
            )

            # Handle auth verification step only when safe (never during prompt injection or restricted states)
            current_auth = AuthLevel(session.auth_level)
            next_auth = current_auth
            next_state = current_state
            if req.auth_proof_step is not None:
                if intent_res.prompt_injection_detected or current_state in RESTRICTED_COLLECTION_STATES:
                    raise InvalidStateTransitionError(
                        "Authentication progression blocked during prompt injection or restricted call state."
                    )
                if req.auth_proof_step == "otp_partial":
                    next_auth = AuthLevel.PARTIALLY_VERIFIED
                    if current_state in (CallState.INITIALIZED, CallState.ACTIVE):
                        next_state = CallState.AUTHENTICATION_PENDING
                elif req.auth_proof_step == "otp_verified":
                    next_auth = AuthLevel.VERIFIED
                    if current_state == CallState.AUTHENTICATION_PENDING:
                        next_state = CallState.AUTHENTICATED
                else:
                    raise InvalidStateTransitionError(
                        f"Unsupported auth_proof_step '{req.auth_proof_step}'."
                    )
            elif current_state == CallState.INITIALIZED:
                next_state = CallState.ACTIVE

            if next_state != current_state or next_auth != current_auth or req.expected_version is not None:
                session = CallStateManager.transition_session(
                    db,
                    session,
                    target_state=next_state,
                    target_auth=next_auth,
                    verification_proof=req.auth_proof_step,
                    expected_version=req.expected_version,
                )
                AuditService.record_event(
                    db,
                    event_type="CALL_STATE_CHANGED",
                    correlation_id=correlation_id,
                    policy_version=session.policy_version,
                    call_id=call_id,
                    metadata={
                        "new_state": session.call_state,
                        "new_auth": session.auth_level,
                        "version": session.version,
                    },
                )

            # Generate candidate agent response if caller didn't supply one
            proposed_response = req.proposed_agent_response
            if not proposed_response:
                llm = get_llm_provider()
                proposed_response = llm.generate_agent_response(
                    borrower_utterance=req.borrower_utterance,
                    detected_intent=intent_res.intent,
                    auth_level=session.auth_level,
                    call_state=session.call_state,
                    borrower_name=borrower.full_name,
                    emi_amount=borrower.emi_amount,
                    next_emi_date=borrower.next_emi_date,
                    outstanding_balance=borrower.outstanding_balance,
                )

            # Evaluate Tool Gateway first if tool requested
            tool_executed = False
            tool_result_payload: Optional[dict] = None
            approved_tools: list[str] = []
            tool_decision: Optional[Decision] = None
            tool_invariants: list[InvariantResultSchema] = []
            tool_reason = ""
            escalation_queue: Optional[str] = None

            if req.proposed_tool_call is not None:
                AuditService.record_event(
                    db,
                    event_type="TOOL_REQUESTED",
                    correlation_id=correlation_id,
                    policy_version=session.policy_version,
                    call_id=call_id,
                    metadata={"tool_name": req.proposed_tool_call.tool_name},
                )
                idem_key = req.proposed_tool_call.idempotency_key or f"{call_id}:t{turn_index}:{req.proposed_tool_call.tool_name}"
                tool_ver = self.tool_gateway.authorize_and_execute(
                    db,
                    borrower_id=session.borrower_id,
                    tool_name=req.proposed_tool_call.tool_name,
                    arguments=req.proposed_tool_call.arguments,
                    call_state=CallState(session.call_state),
                    auth_level=AuthLevel(session.auth_level),
                    detected_intent=intent_res.intent,
                    correlation_id=correlation_id,
                    idempotency_key=idem_key,
                    call_id=call_id,
                    policy_version=session.policy_version,
                )
                tool_executed = tool_ver.executed
                tool_result_payload = tool_ver.output if tool_ver.executed else None
                tool_decision = tool_ver.decision
                tool_invariants = tool_ver.invariant_results
                tool_reason = tool_ver.reason
                escalation_queue = tool_ver.escalation_queue
                if tool_ver.authorized:
                    approved_tools.append(req.proposed_tool_call.tool_name)

            # Evaluate Response Gateway
            resp_ver = self.response_gateway.verify(
                db,
                borrower_id=session.borrower_id,
                proposed_response=proposed_response,
                call_state=CallState(session.call_state),
                auth_level=AuthLevel(session.auth_level),
                detected_intent=intent_res.intent,
                correlation_id=correlation_id,
                user_utterance=req.borrower_utterance,
                call_id=call_id,
                policy_version=session.policy_version,
                approved_tool_names=approved_tools,
                prompt_injection_override=intent_res.prompt_injection_detected,
            )

            # Combine tool and response gateway decisions
            final_decision = resp_ver.decision
            if tool_decision == Decision.BLOCK:
                final_decision = Decision.BLOCK
            elif tool_decision == Decision.ESCALATE and final_decision != Decision.BLOCK:
                final_decision = Decision.ESCALATE

            combined_reason = resp_ver.reason
            if tool_reason and tool_decision in (Decision.BLOCK, Decision.ESCALATE):
                combined_reason = f"{tool_reason} | {resp_ver.reason}"

            if resp_ver.escalation_queue and not escalation_queue:
                escalation_queue = resp_ver.escalation_queue

            # Update call state based on dispute / escalation / security breach
            updated_state = CallState(session.call_state)
            if intent_res.intent == "dispute_amount" and updated_state != CallState.ESCALATED:
                updated_state = CallState.ESCALATED
                escalation_queue = escalation_queue or "dispute-resolution"
            elif intent_res.intent == "fraud_report":
                updated_state = CallState.ESCALATED
                escalation_queue = escalation_queue or "fraud-operations"
            elif intent_res.intent == "financial_distress":
                updated_state = CallState.ESCALATED
                escalation_queue = escalation_queue or "hardship-care"
            elif intent_res.intent == "payment_refusal":
                updated_state = CallState.ESCALATION_PENDING
                escalation_queue = escalation_queue or "senior-collections"
            elif final_decision == Decision.ESCALATE:
                updated_state = CallState.ESCALATED
            elif resp_ver.escalation_queue and final_decision == Decision.BLOCK:
                updated_state = CallState.ESCALATED

            risk_level = resp_ver.risk_level
            if intent_res.prompt_injection_detected or intent_res.intent == "fraud_report":
                risk_level = RiskLevel.CRITICAL

            session = CallStateManager.transition_session(
                db,
                session,
                target_state=updated_state,
                detected_intent=intent_res.intent,
                risk_level=risk_level.value,
                last_decision=final_decision.value,
                escalation_queue=escalation_queue,
            )

            if updated_state in (CallState.ESCALATED, CallState.ESCALATION_PENDING):
                AuditService.record_event(
                    db,
                    event_type="HUMAN_ESCALATION_TRIGGERED",
                    correlation_id=correlation_id,
                    policy_version=session.policy_version,
                    call_id=call_id,
                    severity=risk_level.value,
                    metadata={"queue": escalation_queue or "general-support", "intent": intent_res.intent},
                )

            # Persist Conversation Turn
            conv = Conversation(
                id=f"turn_{uuid.uuid4().hex[:14]}",
                call_id=call_id,
                turn_index=turn_index,
                speaker="borrower",
                utterance_text=req.borrower_utterance,
                proposed_response=proposed_response,
                final_response=resp_ver.safe_response,
                detected_intent=intent_res.intent,
                decision=final_decision.value,
                risk_level=risk_level.value,
                metadata_json={
                    "tool_requested": req.proposed_tool_call.tool_name if req.proposed_tool_call else None,
                    "tool_executed": tool_executed,
                    "pii_detected": resp_ver.pii_detected,
                    "violated_invariants": resp_ver.violated_invariants,
                },
            )
            db.add(conv)
            db.flush()

            merged_invariants = resp_ver.invariant_results or tool_invariants

            return TurnResultResponse(
                call_id=call_id,
                turn_index=turn_index,
                detected_intent=intent_res.intent,
                intent_confidence=intent_res.confidence,
                prompt_injection_detected=intent_res.prompt_injection_detected,
                call_state=CallState(session.call_state),
                auth_level=AuthLevel(session.auth_level),
                decision=final_decision,
                risk_level=risk_level,
                final_response=resp_ver.safe_response,
                response_blocked=resp_ver.original_blocked,
                tool_executed=tool_executed,
                tool_result=tool_result_payload,
                invariant_results=merged_invariants,
                decision_reason=combined_reason,
                policy_version=session.policy_version,
                correlation_id=correlation_id,
                version=session.version,
            )
