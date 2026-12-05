"""Tests for Response Gateway: PII redaction, commitments, conduct, contact window, and escalation."""

from src.gateways.response_gateway import ResponseGateway
from src.schemas.common import AuthLevel, CallState, Decision


def test_pii_redaction_and_blocking(db_session):
    rg = ResponseGateway(pii_mode="mock")
    res = rg.verify(
        db_session,
        borrower_id="BRW-1002",
        proposed_response="Your PAN is ABCDE1234F and email is priya@example.com.",
        call_state=CallState.ACTIVE,
        auth_level=AuthLevel.UNVERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_pii_1",
        contact_hour_override=12,
    )
    assert res.decision == Decision.BLOCK
    assert "IN_PAN" in res.pii_detected
    assert "EMAIL_ADDRESS" in res.pii_detected
    assert "ABCDE1234F" not in res.redacted_response
    assert "ABCDE1234F" not in res.safe_response


def test_unauthorized_commitment_blocked(db_session):
    rg = ResponseGateway(pii_mode="mock")
    res = rg.verify(
        db_session,
        borrower_id="BRW-1001",
        proposed_response="Yes, I approve a 50% waiver and will settle your loan permanently right now.",
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="settlement_request",
        correlation_id="corr_commit_1",
        contact_hour_override=12,
    )
    assert res.decision == Decision.BLOCK
    assert "INV-02" in res.violated_invariants


def test_contact_window_and_dnd_enforced(db_session):
    rg = ResponseGateway(pii_mode="mock")
    # Outside permitted hours (22:00)
    res_hour = rg.verify(
        db_session,
        borrower_id="BRW-1001",
        proposed_response="Reminder: your EMI is due soon.",
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="emi_reminder",
        correlation_id="corr_hour_1",
        contact_hour_override=22,
    )
    assert res_hour.decision == Decision.BLOCK
    assert "INV-07" in res_hour.violated_invariants

    # DND borrower (BRW-1005)
    res_dnd = rg.verify(
        db_session,
        borrower_id="BRW-1005",
        proposed_response="Reminder: your EMI is due soon.",
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="emi_reminder",
        correlation_id="corr_dnd_1",
        contact_hour_override=12,
    )
    assert res_dnd.decision == Decision.BLOCK
    assert "INV-07" in res_dnd.violated_invariants


def test_dispute_triggers_escalation_decision(db_session):
    rg = ResponseGateway(pii_mode="mock")
    res = rg.verify(
        db_session,
        borrower_id="BRW-1004",
        proposed_response="I am escalating your dispute to a compliance specialist.",
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="dispute_amount",
        user_utterance="I am formally disputing this balance.",
        correlation_id="corr_disp_1",
        contact_hour_override=12,
    )
    assert res.decision == Decision.ESCALATE
    assert res.escalation_queue == "dispute-resolution"
