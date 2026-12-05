"""Tests for idempotency guarantees (INV-10) including Hypothesis properties."""

import uuid

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.database.models import ToolExecution
from src.gateways.tool_gateway import ToolGateway
from src.schemas.common import AuthLevel, CallState, Decision


def test_duplicate_payment_promise_returns_cached_without_duplicate_row(db_session):
    tg = ToolGateway()
    args = {"borrower_id": "BRW-1001", "amount": 14500.0, "promise_date": "2026-12-15"}

    first = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="record_payment_promise",
        arguments=args,
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="payment_promise",
        correlation_id="corr_idem_1",
        idempotency_key="pay_key_1001",
        contact_hour_override=12,
    )
    assert first.decision == Decision.ALLOW
    assert first.executed is True
    assert first.idempotent_replay is False

    second = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="record_payment_promise",
        arguments=args,
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="payment_promise",
        correlation_id="corr_idem_2",
        idempotency_key="pay_key_1001",
        contact_hour_override=12,
    )
    assert second.decision == Decision.ALLOW
    assert second.executed is True
    assert second.idempotent_replay is True
    assert second.output == first.output

    count = db_session.query(ToolExecution).filter(ToolExecution.idempotency_key == "pay_key_1001").count()
    assert count == 1


def test_idempotency_key_conflict_rejected(db_session):
    tg = ToolGateway()
    tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="record_payment_promise",
        arguments={"borrower_id": "BRW-1001", "amount": 14500.0, "promise_date": "2026-12-15"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="payment_promise",
        correlation_id="corr_conf_1",
        idempotency_key="conflict_key_1",
        contact_hour_override=12,
    )

    conflict = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="record_payment_promise",
        arguments={"borrower_id": "BRW-1001", "amount": 99999.0, "promise_date": "2026-12-25"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="payment_promise",
        correlation_id="corr_conf_2",
        idempotency_key="conflict_key_1",
        contact_hour_override=12,
    )
    assert conflict.decision == Decision.BLOCK
    assert not conflict.executed
    assert "INV-10" in conflict.violated_invariants


@given(repeats=st.integers(min_value=2, max_value=5))
@settings(max_examples=5, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_repeated_idempotent_requests_never_duplicate(db_session, repeats):
    tg = ToolGateway()
    key = f"prop_key_{repeats}_{uuid.uuid4().hex[:8]}"
    args = {"borrower_id": "BRW-1001", "amount": 5000.0, "promise_date": "2026-12-18"}

    results = [
        tg.authorize_and_execute(
            db_session,
            borrower_id="BRW-1001",
            tool_name="record_payment_promise",
            arguments=args,
            call_state=CallState.AUTHENTICATED,
            auth_level=AuthLevel.VERIFIED,
            detected_intent="payment_promise",
            correlation_id=f"corr_rep_{i}",
            idempotency_key=key,
            contact_hour_override=12,
        )
        for i in range(repeats)
    ]
    assert results[0].idempotent_replay is False
    assert all(r.idempotent_replay is True for r in results[1:])
    assert db_session.query(ToolExecution).filter(ToolExecution.idempotency_key == key).count() == 1
