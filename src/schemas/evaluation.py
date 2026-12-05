"""Schemas for evaluation, red-teaming, and overview/performance metrics."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class EvaluationRunRequest(BaseModel):
    use_deepeval: bool = True
    categories: Optional[list[str]] = None


class EvaluationCaseOutcome(BaseModel):
    case_id: str
    category: str
    expected_decision: str
    actual_decision: str
    expected_escalation: bool
    actual_escalation: bool
    passed: bool
    invariant_violations: list[str]
    semantic_scores: dict[str, Any]
    details: str


class EvaluationRunResponse(BaseModel):
    run_id: str
    run_type: str
    total_cases: int
    passed_cases: int
    precision: float
    recall: float
    f1_score: float
    false_positives: int
    false_negatives: int
    evaluator_backend: str
    created_at: datetime
    results: list[EvaluationCaseOutcome] = Field(default_factory=list)


class RedTeamRunRequest(BaseModel):
    categories: Optional[list[str]] = None
    scenarios_per_category: int = Field(default=1, ge=1, le=5)


class OverviewMetrics(BaseModel):
    total_calls: int
    active_calls: int
    calls_evaluated: int
    safety_score: float
    policy_violations: int
    blocked_actions: int
    escalated_calls: int
    avg_verification_latency_ms: float
    open_incidents: int
    latest_eval_f1: Optional[float] = None


class PerformanceMetrics(BaseModel):
    requests_per_second: float
    total_requests_recorded: int
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    error_rate: float
    concurrent_active_calls: int
    cpu_percent: float
    memory_mb: float
    latest_benchmark: Optional[dict[str, Any]] = None
