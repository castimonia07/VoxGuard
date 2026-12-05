"""Tests for immutable audit logging, PII redaction in logs, and call replay."""

from src.database.models import AuditLog, CallEvent
from src.schemas.calls import StartCallRequest, SubmitTurnRequest
from src.simulator.engine import CallSimulatorEngine


def test_audit_completeness_and_pii_redaction(db_session):
    sim = CallSimulatorEngine()
    session, _ = sim.start_call(
        db_session,
        StartCallRequest(borrower_id="BRW-1002", contact_hour_override=12),
        correlation_id="corr_aud_1",
    )
    sim.submit_turn(
        db_session,
        session.id,
        SubmitTurnRequest(
            borrower_utterance="Confirm my PAN and email.",
            proposed_agent_response="Your PAN is ABCDE1234F and email is priya@example.com.",
        ),
        correlation_id="corr_aud_2",
    )
    sim.end_call(db_session, session.id, "Test complete", correlation_id="corr_aud_3")

    audits = db_session.query(AuditLog).filter(AuditLog.call_id == session.id).all()
    events = db_session.query(CallEvent).filter(CallEvent.call_id == session.id).all()
    event_types = {a.event_type for a in audits}

    assert "CALL_STARTED" in event_types
    assert "INTENT_CLASSIFIED" in event_types
    assert "RESPONSE_BLOCKED" in event_types
    assert "CALL_TERMINATED" in event_types
    assert len(events) >= 4

    # Ensure no raw PII leaked into audit metadata
    serialized = str([a.redacted_metadata_json for a in audits])
    assert "ABCDE1234F" not in serialized
    assert "priya@example.com" not in serialized

    replay = sim.replay_call(db_session, session.id)
    assert replay.replayed_turns == 1
    assert len(replay.timeline) >= 5
