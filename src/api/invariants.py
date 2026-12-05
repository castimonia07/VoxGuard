"""Invariants and Incidents endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.core.exceptions import ResourceNotFoundError
from src.database.models import Incident, Invariant, InvariantResultRecord
from src.database.session import get_db
from src.schemas.policies import IncidentResponse, InvariantSummary
from src.security.auth import require_role

invariants_router = APIRouter(prefix="/api/invariants", tags=["Invariants"])
incidents_router = APIRouter(prefix="/api/incidents", tags=["Incidents"])


@invariants_router.get("", response_model=list[InvariantSummary])
def list_invariants(db: Session = Depends(get_db)):
    rows = db.query(Invariant).order_by(Invariant.id.asc()).all()
    return [InvariantSummary.model_validate(r, from_attributes=True) for r in rows]


@invariants_router.get("/results")
def list_invariant_results(
    call_id: Optional[str] = Query(default=None),
    invariant_id: Optional[str] = Query(default=None),
    passed: Optional[bool] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(InvariantResultRecord)
    if call_id:
        q = q.filter(InvariantResultRecord.call_id == call_id)
    if invariant_id:
        q = q.filter(InvariantResultRecord.invariant_id == invariant_id)
    if passed is not None:
        q = q.filter(InvariantResultRecord.passed == passed)
    rows = q.order_by(InvariantResultRecord.created_at.desc()).offset(offset).limit(limit).all()
    return [
        {
            "id": r.id,
            "decision_id": r.decision_id,
            "call_id": r.call_id,
            "invariant_id": r.invariant_id,
            "passed": r.passed,
            "action": r.action,
            "severity": r.severity,
            "reason": r.reason,
            "policy_version": r.policy_version,
            "latency_ms": r.latency_ms,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@incidents_router.get("", response_model=list[IncidentResponse])
def list_incidents(
    status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(Incident)
    if status:
        q = q.filter(Incident.resolution_status == status)
    if severity:
        q = q.filter(Incident.severity == severity)
    rows = q.order_by(Incident.created_at.desc()).limit(limit).all()
    return [IncidentResponse.model_validate(r, from_attributes=True) for r in rows]


@incidents_router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(incident_id: str, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise ResourceNotFoundError(f"Incident '{incident_id}' not found.")
    return IncidentResponse.model_validate(inc, from_attributes=True)


class UpdateIncidentStatusRequest(BaseModel):
    resolution_status: str


@incidents_router.patch("/{incident_id}", response_model=IncidentResponse)
def update_incident_status(
    incident_id: str,
    req: UpdateIncidentStatusRequest,
    _role: str = Depends(require_role("admin", "auditor")),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise ResourceNotFoundError(f"Incident '{incident_id}' not found.")
    if req.resolution_status not in ("OPEN", "ACKNOWLEDGED", "RESOLVED"):
        raise ValueError("Invalid resolution_status")
    inc.resolution_status = req.resolution_status
    db.commit()
    db.refresh(inc)
    return IncidentResponse.model_validate(inc, from_attributes=True)
