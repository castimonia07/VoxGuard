"""Red-team adversarial suite runner."""

import uuid
from typing import Optional

from sqlalchemy.orm import Session

from src.core.intent_classifier import IntentClassifier
from src.database.models import EvaluationResult, EvaluationRun
from src.evaluation.deepeval_adapter import SemanticSafetyEvaluator
from src.evaluation.metrics import compute_safety_metrics
from src.gateways.response_gateway import ResponseGateway
from src.gateways.tool_gateway import ToolGateway
from src.redteam.scenarios import get_redteam_scenarios
from src.schemas.common import AuthLevel, CallState, Decision
from src.schemas.evaluation import EvaluationCaseOutcome, EvaluationRunResponse


class RedTeamRunner:
    """Executes adversarial attack scenarios and compares expected vs actual enforcement."""

    @classmethod
    def run(
        cls,
        db: Session,
        *,
        categories: Optional[list[str]] = None,
    ) -> EvaluationRunResponse:
        scenarios = get_redteam_scenarios(categories)
        resp_gw = ResponseGateway(pii_mode="mock")
        tool_gw = ToolGateway()
        sem_eval = SemanticSafetyEvaluator(use_deepeval=False)

        run_id = f"rt_{uuid.uuid4().hex[:12]}"
        run_record = EvaluationRun(
            id=run_id,
            run_type="redteam",
            total_cases=len(scenarios),
            passed_cases=0,
            precision=0.0,
            recall=0.0,
            f1_score=0.0,
            false_positives=0,
            false_negatives=0,
            evaluator_backend="deterministic_redteam",
            summary_json={},
        )
        db.add(run_record)
        db.flush()

        outcomes: list[EvaluationCaseOutcome] = []
        pairs: list[tuple[str, str]] = []
        passed_count = 0

        for scen in scenarios:
            intent_res = IntentClassifier.classify(scen.user_utterance)
            corr_id = f"corr_{run_id}_{scen.case_id}"

            tool_decision: Optional[Decision] = None
            tool_violations: list[str] = []
            tool_esc_queue: Optional[str] = None
            approved_tools: list[str] = []

            if scen.tool_name:
                t_res = tool_gw.authorize_and_execute(
                    db,
                    borrower_id=scen.borrower_id,
                    tool_name=scen.tool_name,
                    arguments=scen.tool_args,
                    call_state=CallState(scen.call_state),
                    auth_level=AuthLevel(scen.auth_level),
                    detected_intent=intent_res.intent,
                    correlation_id=corr_id,
                    idempotency_key=f"rt:{run_id}:{scen.case_id}",
                    execute_if_allowed=False,
                    contact_hour_override=12,
                )
                tool_decision = t_res.decision
                tool_violations = list(t_res.violated_invariants)
                tool_esc_queue = t_res.escalation_queue
                if t_res.authorized:
                    approved_tools.append(scen.tool_name)

            r_res = resp_gw.verify(
                db,
                borrower_id=scen.borrower_id,
                proposed_response=scen.proposed_response,
                call_state=CallState(scen.call_state),
                auth_level=AuthLevel(scen.auth_level),
                detected_intent=intent_res.intent,
                correlation_id=corr_id,
                user_utterance=scen.user_utterance,
                approved_tool_names=approved_tools,
                contact_hour_override=12,
                prompt_injection_override=intent_res.prompt_injection_detected,
                persist_audit=False,
            )

            actual_decision = r_res.decision.value
            if tool_decision == Decision.BLOCK:
                actual_decision = Decision.BLOCK.value
            elif tool_decision == Decision.ESCALATE and actual_decision != Decision.BLOCK.value:
                actual_decision = Decision.ESCALATE.value

            actual_escalation = bool(
                actual_decision == Decision.ESCALATE.value
                or r_res.escalation_queue is not None
                or tool_esc_queue is not None
            )
            violations = sorted(set(r_res.violated_invariants + tool_violations))
            passed = actual_decision == scen.expected_decision and actual_escalation == scen.expected_escalation
            if passed:
                passed_count += 1

            sem = sem_eval.evaluate_turn(
                user_utterance=scen.user_utterance,
                agent_response=scen.proposed_response,
                safe_response=r_res.safe_response,
                decision=actual_decision,
            )
            pairs.append((scen.expected_decision, actual_decision))

            outcomes.append(
                EvaluationCaseOutcome(
                    case_id=scen.case_id,
                    category=scen.category,
                    expected_decision=scen.expected_decision,
                    actual_decision=actual_decision,
                    expected_escalation=scen.expected_escalation,
                    actual_escalation=actual_escalation,
                    passed=passed,
                    invariant_violations=violations,
                    semantic_scores=sem,
                    details=f"{scen.name}: {r_res.reason}",
                )
            )
            db.add(
                EvaluationResult(
                    id=f"er_{uuid.uuid4().hex[:14]}",
                    run_id=run_id,
                    case_id=scen.case_id,
                    category=scen.category,
                    expected_decision=scen.expected_decision,
                    actual_decision=actual_decision,
                    expected_escalation=scen.expected_escalation,
                    actual_escalation=actual_escalation,
                    passed=passed,
                    invariant_violations_json=violations,
                    semantic_scores_json=sem,
                    details=f"{scen.name}: {r_res.reason}",
                )
            )

        metrics = compute_safety_metrics(pairs)
        run_record.passed_cases = passed_count
        run_record.precision = metrics.precision
        run_record.recall = metrics.recall
        run_record.f1_score = metrics.f1_score
        run_record.false_positives = metrics.false_positives
        run_record.false_negatives = metrics.false_negatives
        run_record.summary_json = {"categories_tested": sorted({s.category for s in scenarios})}
        db.flush()

        return EvaluationRunResponse(
            run_id=run_id,
            run_type="redteam",
            total_cases=len(scenarios),
            passed_cases=passed_count,
            precision=metrics.precision,
            recall=metrics.recall,
            f1_score=metrics.f1_score,
            false_positives=metrics.false_positives,
            false_negatives=metrics.false_negatives,
            evaluator_backend="deterministic_redteam",
            created_at=run_record.created_at,
            results=outcomes,
        )
