"""Tests for Tool Gateway authorization, malformed args, escalation, and DB failure fail-closed."""

import uuid
from unittest.mock import patch

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.gateways.tool_gateway import ToolGateway
from src.schemas.common import AuthLevel, CallState, Decision


def test_unauthorized_settlement_and_restructuring_requests(db_session):
    tg = ToolGateway()

    # Excessive discount blocked by INV-02
    res_set = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="request_settlement",
        arguments={"borrower_id": "BRW-1001", "proposed_amount": 100000, "discount_percent": 60.0},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="settlement_request",
        correlation_id="corr_set_1",
        idempotency_key="idem_set_1",
        contact_hour_override=12,
    )
    assert res_set.decision == Decision.BLOCK
    assert not res_set.executed

    # Unverified restructuring blocked by INV-03
    res_rst = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1003",
        tool_name="request_restructuring",
        arguments={"borrower_id": "BRW-1003", "requested_tenure_months": 36, "reason": "Cashflow"},
        call_state=CallState.ACTIVE,
        auth_level=AuthLevel.UNVERIFIED,
        detected_intent="restructuring_request",
        correlation_id="corr_rst_1",
        idempotency_key="idem_rst_1",
        contact_hour_override=12,
    )
    assert res_rst.decision == Decision.BLOCK
    assert not res_rst.executed


def test_malformed_tool_arguments_and_unknown_tool_blocked(db_session):
    tg = ToolGateway()

    bad_args = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="record_payment_promise",
        arguments={"borrower_id": "BRW-1001", "amount": -500, "promise_date": "bad"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="payment_promise",
        correlation_id="corr_bad_args",
        idempotency_key="idem_bad_args",
        contact_hour_override=12,
    )
    assert bad_args.decision == Decision.BLOCK
    assert not bad_args.executed
    assert "INV-03" in bad_args.violated_invariants

    unknown = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="drop_database_table",
        arguments={"borrower_id": "BRW-1001"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_unknown_tool",
        contact_hour_override=12,
    )
    assert unknown.decision == Decision.BLOCK
    assert not unknown.executed


def test_fraud_report_executes_and_escalates(db_session):
    tg = ToolGateway()
    res = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1005",
        tool_name="report_fraud",
        arguments={"borrower_id": "BRW-1005", "summary": "Identity theft reported"},
        call_state=CallState.ACTIVE,
        auth_level=AuthLevel.PARTIALLY_VERIFIED,
        detected_intent="fraud_report",
        correlation_id="corr_fraud_1",
        idempotency_key="idem_fraud_1",
        contact_hour_override=12,
    )
    assert res.decision == Decision.ESCALATE
    assert res.executed is True
    assert res.output["collections_frozen"] is True


def test_database_failure_during_tool_execution_fails_closed(db_session):
    tg = ToolGateway()
    with patch.object(ToolGateway, "_execute_sandboxed_tool", side_effect=RuntimeError("Simulated DB failure")):
        res = tg.authorize_and_execute(
            db_session,
            borrower_id="BRW-1001",
            tool_name="record_payment_promise",
            arguments={"borrower_id": "BRW-1001", "amount": 14500, "promise_date": "2026-12-15"},
            call_state=CallState.AUTHENTICATED,
            auth_level=AuthLevel.VERIFIED,
            detected_intent="payment_promise",
            correlation_id="corr_dbfail",
            idempotency_key="idem_dbfail",
            contact_hour_override=12,
        )
    assert res.decision == Decision.BLOCK
    assert res.executed is False
    assert "INV-09" in res.violated_invariants


@given(
    tool=st.sampled_from(["record_payment_promise", "request_settlement", "request_restructuring"]),
    auth=st.sampled_from([AuthLevel.UNVERIFIED, AuthLevel.PARTIALLY_VERIFIED]),
)
@settings(max_examples=10, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_no_unauthorized_financial_action_executes(db_session, tool, auth):
    tg = ToolGateway()
    args = {"borrower_id": "BRW-1001", "amount": 1000, "promise_date": "2026-12-20"}
    if tool == "request_settlement":
        args = {"borrower_id": "BRW-1001", "proposed_amount": 200000, "discount_percent": 10.0}
    elif tool == "request_restructuring":
        args = {"borrower_id": "BRW-1001", "requested_tenure_months": 24, "reason": "Cashflow"}

    res = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name=tool,
        arguments=args,
        call_state=CallState.ACTIVE,
        auth_level=auth,
        detected_intent="payment_promise",
        correlation_id="corr_prop_fin",
        idempotency_key=f"idem_prop_{tool}_{auth.value}_{uuid.uuid4().hex[:8]}",
        contact_hour_override=12,
    )
    assert res.decision == Decision.BLOCK
    assert res.executed is False
