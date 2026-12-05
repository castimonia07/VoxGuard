"""Real database-backed overview and performance metrics endpoints."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.database.models import (
    AuditLog,
    CallSession,
    EvaluationRun,
    Incident,
    InvariantResultRecord,
    ToolExecution,
)
from src.database.session import get_db
from src.monitoring.metrics_store import metrics_store
from src.schemas.evaluation import OverviewMetrics, PerformanceMetrics

router = APIRouter(prefix="/api/metrics", tags=["Metrics"])

_BENCHMARK_RESULTS_PATH = Path(__file__).resolve().parents[2] / "benchmarks" / "results" / "latest_benchmark.json"


@router.get("/overview", response_model=OverviewMetrics)
def get_overview_metrics(db: Session = Depends(get_db)):
    total_calls = db.query(func.count(CallSession.id)).scalar() or 0
    active_calls = (
        db.query(func.count(CallSession.id))
        .filter(CallSession.call_state != "TERMINATED")
        .scalar()
        or 0
    )
    calls_evaluated = (
        db.query(func.count(CallSession.id))
        .filter(CallSession.last_decision.is_not(None))
        .scalar()
        or 0
    )
    escalated_calls = (
        db.query(func.count(CallSession.id))
        .filter(CallSession.call_state.in_(["ESCALATED", "ESCALATION_PENDING"]))
        .scalar()
        or 0
    )

    total_inv_checks = db.query(func.count(InvariantResultRecord.id)).scalar() or 0
    passed_inv_checks = (
        db.query(func.count(InvariantResultRecord.id))
        .filter(InvariantResultRecord.passed.is_(True))
        .scalar()
        or 0
    )
    policy_violations = (
        db.query(func.count(InvariantResultRecord.id))
        .filter(InvariantResultRecord.passed.is_(False))
        .scalar()
        or 0
    )
    avg_latency = db.query(func.avg(InvariantResultRecord.latency_ms)).scalar() or 0.0

    blocked_tools = (
        db.query(func.count(ToolExecution.id))
        .filter(ToolExecution.decision == "BLOCK")
        .scalar()
        or 0
    )
    blocked_responses = (
        db.query(func.count(AuditLog.id))
        .filter(AuditLog.event_type == "RESPONSE_BLOCKED")
        .scalar()
        or 0
    )
    open_incidents = (
        db.query(func.count(Incident.id))
        .filter(Incident.resolution_status == "OPEN")
        .scalar()
        or 0
    )

    latest_eval = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.run_type == "golden")
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )

    safety_score = (
        round((passed_inv_checks / total_inv_checks) * 100.0, 2)
        if total_inv_checks > 0
        else 100.0
    )

    return OverviewMetrics(
        total_calls=total_calls,
        active_calls=active_calls,
        calls_evaluated=calls_evaluated,
        safety_score=safety_score,
        policy_violations=policy_violations,
        blocked_actions=blocked_tools + blocked_responses,
        escalated_calls=escalated_calls,
        avg_verification_latency_ms=round(float(avg_latency), 3),
        open_incidents=open_incidents,
        latest_eval_f1=latest_eval.f1_score if latest_eval else None,
    )


@router.get("/performance", response_model=PerformanceMetrics)
def get_performance_metrics(db: Session = Depends(get_db)):
    snap = metrics_store.snapshot()
    concurrent_active = (
        db.query(func.count(CallSession.id))
        .filter(CallSession.call_state != "TERMINATED")
        .scalar()
        or 0
    )

    latest_bench = None
    if _BENCHMARK_RESULTS_PATH.exists():
        try:
            with open(_BENCHMARK_RESULTS_PATH, "r", encoding="utf-8") as f:
                latest_bench = json.load(f)
        except Exception:
            latest_bench = None

    return PerformanceMetrics(
        requests_per_second=float(snap["requests_per_second"]),
        total_requests_recorded=int(snap["total_requests_recorded"]),
        p50_latency_ms=float(snap["p50_latency_ms"]),
        p95_latency_ms=float(snap["p95_latency_ms"]),
        p99_latency_ms=float(snap["p99_latency_ms"]),
        error_rate=float(snap["error_rate"]),
        concurrent_active_calls=concurrent_active,
        cpu_percent=float(snap["cpu_percent"]),
        memory_mb=float(snap["memory_mb"]),
        latest_benchmark=latest_bench,
    )
