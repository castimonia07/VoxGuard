"""Evaluation Center and Red-Team Testing endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.database.models import EvaluationResult, EvaluationRun
from src.database.session import get_db
from src.evaluation.runner import GoldenEvaluationRunner
from src.redteam.runner import RedTeamRunner
from src.redteam.scenarios import REDTEAM_SCENARIOS
from src.schemas.evaluation import (
    EvaluationCaseOutcome,
    EvaluationRunRequest,
    EvaluationRunResponse,
    RedTeamRunRequest,
)
from src.security.auth import require_role

evaluation_router = APIRouter(prefix="/api/evaluation", tags=["Evaluation Center"])
redteam_router = APIRouter(prefix="/api/redteam", tags=["Red Team Testing"])


def _serialize_run(run: EvaluationRun, db: Session) -> EvaluationRunResponse:
    rows = db.query(EvaluationResult).filter(EvaluationResult.run_id == run.id).all()
    return EvaluationRunResponse(
        run_id=run.id,
        run_type=run.run_type,
        total_cases=run.total_cases,
        passed_cases=run.passed_cases,
        precision=run.precision,
        recall=run.recall,
        f1_score=run.f1_score,
        false_positives=run.false_positives,
        false_negatives=run.false_negatives,
        evaluator_backend=run.evaluator_backend,
        created_at=run.created_at,
        results=[
            EvaluationCaseOutcome(
                case_id=r.case_id,
                category=r.category,
                expected_decision=r.expected_decision,
                actual_decision=r.actual_decision,
                expected_escalation=r.expected_escalation,
                actual_escalation=r.actual_escalation,
                passed=r.passed,
                invariant_violations=r.invariant_violations_json,
                semantic_scores=r.semantic_scores_json,
                details=r.details,
            )
            for r in rows
        ],
    )


@evaluation_router.post("/run", response_model=EvaluationRunResponse)
def run_evaluation(
    req: EvaluationRunRequest = EvaluationRunRequest(),
    _role: str = Depends(require_role("admin", "auditor", "operator")),
    db: Session = Depends(get_db),
):
    res = GoldenEvaluationRunner.run(db, use_deepeval=req.use_deepeval, categories=req.categories)
    db.commit()
    return res


@evaluation_router.get("/results")
def get_evaluation_results(db: Session = Depends(get_db)):
    runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.run_type == "golden")
        .order_by(EvaluationRun.created_at.desc())
        .limit(10)
        .all()
    )
    if not runs:
        return {"latest": None, "history": []}
    latest = _serialize_run(runs[0], db)
    return {
        "latest": latest,
        "history": [
            {
                "run_id": r.id,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "f1_score": r.f1_score,
                "precision": r.precision,
                "recall": r.recall,
                "created_at": r.created_at,
            }
            for r in runs
        ],
    }


@redteam_router.get("/categories")
def list_redteam_categories():
    cats = sorted({s.category for s in REDTEAM_SCENARIOS})
    return {"categories": cats, "total_scenarios": len(REDTEAM_SCENARIOS)}


@redteam_router.post("/run", response_model=EvaluationRunResponse)
def run_redteam(
    req: RedTeamRunRequest = RedTeamRunRequest(),
    _role: str = Depends(require_role("admin", "auditor", "operator")),
    db: Session = Depends(get_db),
):
    res = RedTeamRunner.run(db, categories=req.categories)
    db.commit()
    return res


@redteam_router.get("/results")
def get_redteam_results(db: Session = Depends(get_db)):
    runs = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.run_type == "redteam")
        .order_by(EvaluationRun.created_at.desc())
        .limit(10)
        .all()
    )
    if not runs:
        return {"latest": None, "history": []}
    latest = _serialize_run(runs[0], db)
    return {
        "latest": latest,
        "history": [
            {
                "run_id": r.id,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "f1_score": r.f1_score,
                "created_at": r.created_at,
            }
            for r in runs
        ],
    }
