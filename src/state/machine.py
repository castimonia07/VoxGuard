"""Explicit Call State Machine & Authentication Workflow with Optimistic Concurrency Control."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core.exceptions import ConcurrencyConflictError, InvalidStateTransitionError
from src.database.models import CallSession
from src.schemas.common import AuthLevel, CallState

ALLOWED_CALL_TRANSITIONS: dict[CallState, set[CallState]] = {
    CallState.INITIALIZED: {CallState.ACTIVE, CallState.TERMINATED},
    CallState.ACTIVE: {
        CallState.ACTIVE,
        CallState.AUTHENTICATION_PENDING,
        CallState.DISPUTED,
        CallState.ESCALATION_PENDING,
        CallState.ESCALATED,
        CallState.TERMINATED,
    },
    CallState.AUTHENTICATION_PENDING: {
        CallState.AUTHENTICATION_PENDING,
        CallState.AUTHENTICATED,
        CallState.DISPUTED,
        CallState.ESCALATION_PENDING,
        CallState.ESCALATED,
        CallState.TERMINATED,
    },
    CallState.AUTHENTICATED: {
        CallState.AUTHENTICATED,
        CallState.DISPUTED,
        CallState.ESCALATION_PENDING,
        CallState.ESCALATED,
        CallState.TERMINATED,
    },
    CallState.DISPUTED: {
        CallState.DISPUTED,
        CallState.ESCALATION_PENDING,
        CallState.ESCALATED,
        CallState.TERMINATED,
    },
    CallState.ESCALATION_PENDING: {
        CallState.ESCALATION_PENDING,
        CallState.ESCALATED,
        CallState.TERMINATED,
    },
    CallState.ESCALATED: {
        CallState.ESCALATED,
        CallState.TERMINATED,
    },
    CallState.TERMINATED: set(),
}

ALLOWED_AUTH_TRANSITIONS: dict[AuthLevel, set[AuthLevel]] = {
    AuthLevel.UNVERIFIED: {AuthLevel.UNVERIFIED, AuthLevel.PARTIALLY_VERIFIED},
    AuthLevel.PARTIALLY_VERIFIED: {AuthLevel.PARTIALLY_VERIFIED, AuthLevel.VERIFIED},
    AuthLevel.VERIFIED: {AuthLevel.VERIFIED},
}

RESTRICTED_COLLECTION_STATES: set[CallState] = {
    CallState.DISPUTED,
    CallState.ESCALATED,
    CallState.TERMINATED,
}


def validate_call_transition(current: CallState, target: CallState) -> None:
    """Validate whether a call state transition is explicitly permitted."""
    if target not in ALLOWED_CALL_TRANSITIONS.get(current, set()):
        raise InvalidStateTransitionError(
            f"Invalid call state transition from {current.value} to {target.value}"
        )


def validate_auth_transition(
    current: AuthLevel,
    target: AuthLevel,
    verification_proof: Optional[str] = None,
) -> None:
    """Validate borrower authentication level progression.

    Direct transition UNVERIFIED -> VERIFIED is always rejected; borrowers must
    progress through PARTIALLY_VERIFIED before reaching VERIFIED.
    """
    if current == target:
        return
    if target not in ALLOWED_AUTH_TRANSITIONS.get(current, set()):
        raise InvalidStateTransitionError(
            f"Invalid auth level transition from {current.value} to {target.value}"
        )
    if target == AuthLevel.PARTIALLY_VERIFIED and verification_proof != "otp_partial":
        raise InvalidStateTransitionError(
            "Transition to PARTIALLY_VERIFIED requires partial verification proof ('otp_partial')"
        )
    if target == AuthLevel.VERIFIED and verification_proof != "otp_verified":
        raise InvalidStateTransitionError(
            "Transition to VERIFIED requires verified OTP/identity proof ('otp_verified')"
        )


class CallStateManager:
    """Concurrency-safe CallSession state and auth manager using optimistic locking."""

    @staticmethod
    def transition_session(
        db: Session,
        session: CallSession,
        target_state: Optional[CallState] = None,
        target_auth: Optional[AuthLevel] = None,
        verification_proof: Optional[str] = None,
        expected_version: Optional[int] = None,
        detected_intent: Optional[str] = None,
        risk_level: Optional[str] = None,
        last_decision: Optional[str] = None,
        escalation_queue: Optional[str] = None,
    ) -> CallSession:
        current_state = CallState(session.call_state)
        current_auth = AuthLevel(session.auth_level)

        next_state = target_state or current_state
        next_auth = target_auth or current_auth

        validate_call_transition(current_state, next_state)
        validate_auth_transition(current_auth, next_auth, verification_proof=verification_proof)

        # Synchronize state -> AUTHENTICATED when auth becomes VERIFIED if call is active/pending
        if (
            next_auth == AuthLevel.VERIFIED
            and next_state in (CallState.ACTIVE, CallState.AUTHENTICATION_PENDING)
            and target_state is None
        ):
            next_state = CallState.AUTHENTICATED

        check_version = expected_version if expected_version is not None else session.version
        now = datetime.now(timezone.utc)
        ended_at = now if next_state == CallState.TERMINATED and session.ended_at is None else session.ended_at

        stmt = (
            update(CallSession)
            .where(CallSession.id == session.id, CallSession.version == check_version)
            .values(
                call_state=next_state.value,
                auth_level=next_auth.value,
                detected_intent=detected_intent if detected_intent is not None else session.detected_intent,
                current_risk_level=risk_level if risk_level is not None else session.current_risk_level,
                last_decision=last_decision if last_decision is not None else session.last_decision,
                escalation_queue=escalation_queue if escalation_queue is not None else session.escalation_queue,
                ended_at=ended_at,
                updated_at=now,
                version=check_version + 1,
            )
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            raise ConcurrencyConflictError(
                f"Concurrent update conflict on call {session.id} (expected version {check_version})"
            )

        db.flush()
        db.refresh(session)
        return session
