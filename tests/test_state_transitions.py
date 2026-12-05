"""Tests for Call State Machine and Auth Level transitions including Hypothesis property checks."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.core.exceptions import InvalidStateTransitionError
from src.database.models import CallSession
from src.schemas.common import AuthLevel, CallState
from src.state.machine import (
    ALLOWED_CALL_TRANSITIONS,
    CallStateManager,
    validate_auth_transition,
    validate_call_transition,
)


def test_terminated_cannot_transition_back_to_active():
    with pytest.raises(InvalidStateTransitionError):
        validate_call_transition(CallState.TERMINATED, CallState.ACTIVE)


def test_unverified_cannot_jump_to_verified_without_workflow_proof():
    with pytest.raises(InvalidStateTransitionError):
        validate_auth_transition(AuthLevel.UNVERIFIED, AuthLevel.VERIFIED, verification_proof=None)


def test_valid_auth_progression_workflow(db_session):
    session = CallSession(
        id="call_state_01",
        borrower_id="BRW-1001",
        call_state=CallState.ACTIVE.value,
        auth_level=AuthLevel.UNVERIFIED.value,
        policy_version="v1.0.0",
    )
    db_session.add(session)
    db_session.flush()

    session = CallStateManager.transition_session(
        db_session,
        session,
        target_state=CallState.AUTHENTICATION_PENDING,
        target_auth=AuthLevel.PARTIALLY_VERIFIED,
        verification_proof="otp_partial",
    )
    assert session.auth_level == AuthLevel.PARTIALLY_VERIFIED.value
    assert session.version == 2

    session = CallStateManager.transition_session(
        db_session,
        session,
        target_state=CallState.AUTHENTICATED,
        target_auth=AuthLevel.VERIFIED,
        verification_proof="otp_verified",
    )
    assert session.auth_level == AuthLevel.VERIFIED.value
    assert session.call_state == CallState.AUTHENTICATED.value
    assert session.version == 3


@given(
    src=st.sampled_from(list(CallState)),
    dst=st.sampled_from(list(CallState)),
)
def test_property_state_transition_matrix_enforced(src: CallState, dst: CallState):
    if dst in ALLOWED_CALL_TRANSITIONS[src]:
        validate_call_transition(src, dst)
    else:
        with pytest.raises(InvalidStateTransitionError):
            validate_call_transition(src, dst)
