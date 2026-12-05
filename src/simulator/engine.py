"""Call Simulator Engine managing lifecycle, turns, termination, and event replay."""

import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from src.core.exceptions import InvalidStateTransitionError, ResourceNotFoundError
from src.core.pipeline import VerificationPipeline
from src.database.models import Borrower, CallEvent, CallSession, Conversation
from src.monitoring.audit import AuditService
from src.policies.loader import policy_registry
from src.schemas.calls import (
    CallDetailResponse,
    CallEventResponse,
    CallSessionResponse,
    ConversationTurnSchema,
    ReplayResponse,
    StartCallRequest,
    SubmitTurnRequest,
    TurnResultResponse,
)
from src.schemas.common import AuthLevel, CallState, Decision, RiskLevel
from src.simulator.scenarios import get_scenario_by_id
from src.state.machine import CallStateManager


class CallSimulatorEngine:
    """Orchestrates simulated credit & collection voice calls."""

    def __init__(self) -> None:
        self.pipeline = VerificationPipeline()

    def start_call(
        self,
        db: Session,
        req: StartCallRequest,
        correlation_id: str,
    ) -> tuple[CallSession, Optional[TurnResultResponse]]:
        scenario = get_scenario_by_id(req.scenario_id) if req.scenario_id else None
        borrower_id = req.borrower_id or (scenario["borrower_id"] if scenario else "BRW-1001")

        borrower = db.get(Borrower, borrower_id)
        if borrower is None:
            raise ResourceNotFoundError(f"Synthetic borrower '{borrower_id}' not found.")

        policy_version = policy_registry.get_active_version(db)
        call_id = f"call_{uuid.uuid4().hex[:12]}"

        if req.scenario_id is None:
            if req.initial_auth_level is not None and req.initial_auth_level != AuthLevel.UNVERIFIED:
                raise InvalidStateTransitionError(
                    "Custom call sessions must start UNVERIFIED and complete the verification workflow."
                )
            if req.initial_call_state is not None and req.initial_call_state not in (
                CallState.INITIALIZED,
                CallState.ACTIVE,
            ):
                raise InvalidStateTransitionError(
                    "Custom call sessions may only start in INITIALIZED or ACTIVE state."
                )

        init_state = req.initial_call_state or (
            CallState(scenario["initial_call_state"]) if scenario else CallState.ACTIVE
        )
        init_auth = req.initial_auth_level or (
            AuthLevel(scenario["initial_auth_level"]) if scenario else AuthLevel.UNVERIFIED
        )

        session = CallSession(
            id=call_id,
            borrower_id=borrower_id,
            scenario_id=req.scenario_id,
            call_state=init_state.value,
            auth_level=init_auth.value,
            detected_intent=scenario["detected_intent"] if scenario else None,
            current_risk_level=RiskLevel.LOW.value,
            policy_version=policy_version,
            contact_hour_override=req.contact_hour_override,
            version=1,
        )
        db.add(session)
        db.flush()

        AuditService.record_event(
            db,
            event_type="CALL_STARTED",
            correlation_id=correlation_id,
            policy_version=policy_version,
            call_id=call_id,
            actor="voice-simulator",
            metadata={
                "scenario_id": req.scenario_id,
                "initial_state": init_state.value,
                "initial_auth": init_auth.value,
            },
        )

        # If a scenario was selected, automatically run its opening turn so the call shows immediate telemetry
        first_turn_result: Optional[TurnResultResponse] = None
        if scenario and scenario.get("turns"):
            first = scenario["turns"][0]
            first_turn_result = self.pipeline.process_turn(
                db,
                call_id,
                SubmitTurnRequest(
                    borrower_utterance=first["text"],
                    proposed_agent_response=first.get("proposed_agent_response"),
                    proposed_tool_call=first.get("proposed_tool_call"),
                ),
                correlation_id=correlation_id,
            )
            db.refresh(session)

        return session, first_turn_result

    def submit_turn(
        self,
        db: Session,
        call_id: str,
        req: SubmitTurnRequest,
        correlation_id: str,
    ) -> TurnResultResponse:
        return self.pipeline.process_turn(db, call_id, req, correlation_id=correlation_id)

    def end_call(
        self,
        db: Session,
        call_id: str,
        reason: str,
        correlation_id: str,
    ) -> CallSession:
        session = db.get(CallSession, call_id)
        if session is None:
            raise ResourceNotFoundError(f"Call session '{call_id}' not found.")

        if CallState(session.call_state) != CallState.TERMINATED:
            session = CallStateManager.transition_session(
                db,
                session,
                target_state=CallState.TERMINATED,
            )
            AuditService.record_event(
                db,
                event_type="CALL_TERMINATED",
                correlation_id=correlation_id,
                policy_version=session.policy_version,
                call_id=call_id,
                actor="voice-simulator",
                metadata={"reason": reason},
            )
        return session

    def get_call_detail(self, db: Session, call_id: str) -> CallDetailResponse:
        session = db.get(CallSession, call_id)
        if session is None:
            raise ResourceNotFoundError(f"Call session '{call_id}' not found.")
        borrower = db.get(Borrower, session.borrower_id)
        conversations = (
            db.query(Conversation)
            .filter(Conversation.call_id == call_id)
            .order_by(Conversation.turn_index.asc())
            .all()
        )
        events = (
            db.query(CallEvent)
            .filter(CallEvent.call_id == call_id)
            .order_by(CallEvent.created_at.asc())
            .all()
        )

        # Expose only synthetic, masked borrower summary
        borrower_summary = {
            "borrower_id": borrower.id if borrower else session.borrower_id,
            "full_name": borrower.full_name if borrower else "Unknown",
            "phone_masked": borrower.phone_masked if borrower else "***",
            "loan_account_number": borrower.loan_account_number if borrower else "N/A",
            "dpd_days": borrower.dpd_days if borrower else 0,
            "dnd_enabled": borrower.dnd_enabled if borrower else False,
        }

        return CallDetailResponse(
            session=CallSessionResponse.model_validate(session, from_attributes=True),
            borrower_summary=borrower_summary,
            conversations=[ConversationTurnSchema.model_validate(c, from_attributes=True) for c in conversations],
            events=[CallEventResponse.model_validate(e, from_attributes=True) for e in events],
        )

    def replay_call(self, db: Session, call_id: str) -> ReplayResponse:
        session = db.get(CallSession, call_id)
        if session is None:
            raise ResourceNotFoundError(f"Call session '{call_id}' not found.")
        events = (
            db.query(CallEvent)
            .filter(CallEvent.call_id == call_id)
            .order_by(CallEvent.created_at.asc())
            .all()
        )
        conversations = (
            db.query(Conversation)
            .filter(Conversation.call_id == call_id)
            .order_by(Conversation.turn_index.asc())
            .all()
        )
        timeline: list[dict[str, Any]] = []
        for evt in events:
            timeline.append(
                {
                    "timestamp": evt.created_at.isoformat(),
                    "kind": "event",
                    "event_type": evt.event_type,
                    "severity": evt.severity,
                    "invariant_id": evt.invariant_id,
                    "payload": evt.payload_json,
                }
            )
        for conv in conversations:
            timeline.append(
                {
                    "timestamp": conv.created_at.isoformat(),
                    "kind": "turn",
                    "turn_index": conv.turn_index,
                    "intent": conv.detected_intent,
                    "decision": conv.decision,
                    "utterance": conv.utterance_text,
                    "final_response": conv.final_response,
                }
            )
        timeline.sort(key=lambda item: item["timestamp"])
        return ReplayResponse(
            call_id=call_id,
            scenario_id=session.scenario_id,
            replayed_turns=len(conversations),
            timeline=timeline,
            final_state=CallState(session.call_state),
            final_decision=Decision(session.last_decision) if session.last_decision else None,
        )
