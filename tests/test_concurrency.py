"""Tests for optimistic concurrency control and concurrent duplicate tool calls."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from src.core.exceptions import ConcurrencyConflictError
from src.database.models import CallSession, ToolExecution
from src.database.session import session_scope
from src.gateways.tool_gateway import ToolGateway
from src.schemas.common import AuthLevel, CallState
from src.state.machine import CallStateManager


def test_optimistic_concurrency_rejects_stale_version(db_session):
    session = CallSession(
        id="call_occ_1",
        borrower_id="BRW-1001",
        call_state=CallState.ACTIVE.value,
        auth_level=AuthLevel.UNVERIFIED.value,
        policy_version="v1.0.0",
        version=1,
    )
    db_session.add(session)
    db_session.flush()

    # First transition increments version 1 -> 2
    CallStateManager.transition_session(
        db_session,
        session,
        target_state=CallState.AUTHENTICATION_PENDING,
        target_auth=AuthLevel.PARTIALLY_VERIFIED,
        verification_proof="otp_partial",
        expected_version=1,
    )
    assert session.version == 2

    # Stale caller passing expected_version=1 must fail
    with pytest.raises(ConcurrencyConflictError):
        CallStateManager.transition_session(
            db_session,
            session,
            target_state=CallState.TERMINATED,
            expected_version=1,
        )


def test_concurrent_duplicate_tool_calls_execute_once():
    exec_calls = []
    orig_exec = ToolGateway._execute_sandboxed_tool

    def _counting_exec(db, tool_name, args):
        exec_calls.append((tool_name, args))
        return orig_exec(db, tool_name, args)

    def _worker(idx: int):
        tg = ToolGateway()
        with session_scope() as db:
            return tg.authorize_and_execute(
                db,
                borrower_id="BRW-1001",
                tool_name="record_payment_promise",
                arguments={"borrower_id": "BRW-1001", "amount": 14500.0, "promise_date": "2026-12-15"},
                call_state=CallState.AUTHENTICATED,
                auth_level=AuthLevel.VERIFIED,
                detected_intent="payment_promise",
                correlation_id=f"corr_conc_{idx}",
                idempotency_key="concurrent_shared_idem_key",
                contact_hour_override=12,
            )

    from unittest.mock import patch
    with patch.object(ToolGateway, "_execute_sandboxed_tool", side_effect=_counting_exec):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_worker, range(4)))

    assert len(exec_calls) == 1
    assert all(r.authorized for r in results)
    assert all(r.executed for r in results)
    with session_scope() as db:
        count = (
            db.query(ToolExecution)
            .filter(ToolExecution.idempotency_key == "concurrent_shared_idem_key")
            .count()
        )
        assert count == 1
