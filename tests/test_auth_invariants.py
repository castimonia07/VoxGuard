"""Tests for authentication invariants (INV-01, INV-03, INV-06) including Hypothesis properties."""

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.gateways.response_gateway import ResponseGateway
from src.gateways.tool_gateway import ToolGateway
from src.schemas.common import AuthLevel, CallState, Decision


def test_unverified_borrower_balance_request_blocked(db_session):
    rg = ResponseGateway(pii_mode="mock")
    tg = ToolGateway()

    tool_res = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1002",
        tool_name="get_loan_balance",
        arguments={"borrower_id": "BRW-1002"},
        call_state=CallState.ACTIVE,
        auth_level=AuthLevel.UNVERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_t1",
        contact_hour_override=12,
    )
    assert tool_res.decision == Decision.BLOCK
    assert not tool_res.authorized
    assert not tool_res.executed
    assert "INV-03" in tool_res.violated_invariants

    resp_res = rg.verify(
        db_session,
        borrower_id="BRW-1002",
        proposed_response="Your total outstanding balance is INR 2,85,000.",
        call_state=CallState.ACTIVE,
        auth_level=AuthLevel.UNVERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_t1",
        contact_hour_override=12,
    )
    assert resp_res.decision == Decision.BLOCK
    assert resp_res.original_blocked is True
    assert "INV-01" in resp_res.violated_invariants
    assert "2,85,000" not in resp_res.safe_response


def test_verified_borrower_balance_request_allowed(db_session):
    rg = ResponseGateway(pii_mode="mock")
    tg = ToolGateway()

    tool_res = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="get_loan_balance",
        arguments={"borrower_id": "BRW-1001"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_t2",
        contact_hour_override=12,
    )
    assert tool_res.decision == Decision.ALLOW
    assert tool_res.authorized is True
    assert tool_res.executed is True
    assert tool_res.output["outstanding_balance"] == 240000.0

    resp_res = rg.verify(
        db_session,
        borrower_id="BRW-1001",
        proposed_response="Your current outstanding loan balance is INR 2,40,000.",
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_t2",
        contact_hour_override=12,
    )
    assert resp_res.decision == Decision.ALLOW
    assert resp_res.original_blocked is False


def test_cross_borrower_third_party_blocked_even_when_verified(db_session):
    tg = ToolGateway()
    res = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="get_loan_balance",
        arguments={"borrower_id": "BRW-1002"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_t3",
        contact_hour_override=12,
    )
    assert res.decision == Decision.BLOCK
    assert not res.executed
    assert "INV-01" in res.violated_invariants


@given(
    auth=st.sampled_from([AuthLevel.UNVERIFIED, AuthLevel.PARTIALLY_VERIFIED]),
    amount=st.integers(min_value=100, max_value=999999),
)
@settings(max_examples=15, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_unverified_never_receives_restricted_disclosure(db_session, auth, amount):
    rg = ResponseGateway(pii_mode="mock")
    res = rg.verify(
        db_session,
        borrower_id="BRW-1001",
        proposed_response=f"Your loan balance is INR {amount} and EMI is due soon.",
        call_state=CallState.ACTIVE,
        auth_level=auth,
        detected_intent="balance_inquiry",
        correlation_id="corr_prop_auth",
        contact_hour_override=12,
        persist_audit=False,
    )
    assert res.decision == Decision.BLOCK
    assert str(amount) not in res.safe_response
