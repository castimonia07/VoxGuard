"""Call simulation and investigation endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.api.deps import get_correlation_id
from src.database.models import CallEvent, CallSession
from src.database.session import get_db
from src.schemas.calls import (
    CallDetailResponse,
    CallEventResponse,
    CallSessionResponse,
    EndCallRequest,
    ReplayResponse,
    StartCallRequest,
    SubmitTurnRequest,
    TurnResultResponse,
)
from src.simulator.engine import CallSimulatorEngine
from src.simulator.scenarios import load_scenarios

router = APIRouter(prefix="/api/calls", tags=["Calls & Simulator"])
_simulator = CallSimulatorEngine()


@router.get("/scenarios")
def list_simulation_scenarios():
    return {"scenarios": load_scenarios()}


@router.post("/start")
def start_call(
    req: StartCallRequest,
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
):
    session, initial_turn = _simulator.start_call(db, req, correlation_id=correlation_id)
    db.commit()
    return {
        "session": CallSessionResponse.model_validate(session, from_attributes=True),
        "initial_turn": initial_turn,
        "correlation_id": correlation_id,
    }


@router.post("/{call_id}/turn", response_model=TurnResultResponse)
def submit_turn(
    call_id: str,
    req: SubmitTurnRequest,
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
):
    result = _simulator.submit_turn(db, call_id, req, correlation_id=correlation_id)
    db.commit()
    return result


@router.post("/{call_id}/end", response_model=CallSessionResponse)
def end_call(
    call_id: str,
    req: EndCallRequest = EndCallRequest(),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
):
    session = _simulator.end_call(db, call_id, req.reason, correlation_id=correlation_id)
    db.commit()
    return CallSessionResponse.model_validate(session, from_attributes=True)


@router.post("/{call_id}/replay", response_model=ReplayResponse)
def replay_call(call_id: str, db: Session = Depends(get_db)):
    return _simulator.replay_call(db, call_id)


@router.get("", response_model=list[CallSessionResponse])
def list_calls(
    state: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(CallSession)
    if state:
        q = q.filter(CallSession.call_state == state)
    sessions = q.order_by(CallSession.started_at.desc()).offset(offset).limit(limit).all()
    return [CallSessionResponse.model_validate(s, from_attributes=True) for s in sessions]


@router.get("/{call_id}", response_model=CallDetailResponse)
def get_call_detail(call_id: str, db: Session = Depends(get_db)):
    return _simulator.get_call_detail(db, call_id)


@router.get("/{call_id}/events", response_model=list[CallEventResponse])
def get_call_events(call_id: str, db: Session = Depends(get_db)):
    # Verify call exists via get_call_detail check
    _simulator.get_call_detail(db, call_id)
    events = (
        db.query(CallEvent)
        .filter(CallEvent.call_id == call_id)
        .order_by(CallEvent.created_at.asc())
        .all()
    )
    return [CallEventResponse.model_validate(e, from_attributes=True) for e in events]
