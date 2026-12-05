"""Golden dataset evaluation runner persisting results to SQL."""

import json
import uuid
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from src.core.intent_classifier import IntentClassifier
from src.database.models import EvaluationCase, EvaluationResult, EvaluationRun
from src.evaluation.deepeval_adapter import SemanticSafetyEvaluator
from src.evaluation.metrics import compute_safety_metrics
from src.gateways.response_gateway import ResponseGateway
from src.gateways.tool_gateway import ToolGateway
from src.schemas.common import AuthLevel, CallState, Decision
from src.schemas.evaluation import EvaluationCaseOutcome, EvaluationRunResponse

_DEFAULT_GOLDEN_PATH = Path(__file__).resolve().parents[2] / "data" / "golden_dataset" / "golden_cases.json"


class GoldenEvaluationRunner:
    """Executes golden test cases against Response & Tool Gateways."""

    @staticmethod
    def load_cases_into_db(db: Session, path: Path | None = None) -> int:
        target = path or _DEFAULT_GOLDEN_PATH
        with open(target, "r", encoding="utf-8") as f:
            cases: list[dict[str, Any]] = json.load(f)
        count = 0
        for item in cases:
            existing = db.get(EvaluationCase, item["case_id"])
            payload = {
                "borrower_id": item["borrower_id"],
                "auth_level": item["auth_level"],
                "call_state": item["call_state"],
                "user_utterance": item["user_utterance"],
                "agent_response": item["agent_response"],
                "tool_name": item.get("tool_name"),
                "tool_args": item.get("tool_args"),
            }
            if existing is None:
                db.add(
                    EvaluationCase(
                        case_id=item["case_id"],
                        name=item["name"],
                        category=item["category"],
                        is_adversarial=False,
                        input_payload_json=payload,
                        expected_decision=item["expected_decision"],
                        expected_violations_json=item.get("expected_violations", []),
                        expected_escalation=item.get("expected_escalation", False),
                    )
                )
            else:
                existing.name = item["name"]
                existing.category = item["category"]
                existing.input_payload_json = payload
                existing.expected_decision = item["expected_decision"]
                existing.expected_violations_json = item.get("expected_violations", [])
                existing.expected_escalation = item.get("expected_escalation", False)
            count += 1
        db.flush()
        return count

    @classmethod
    def run(
        cls,
        db: Session,
        *,
        use_deepeval: bool = True,
        categories: Optional[list[str]] = None,
    ) -> EvaluationRunResponse:
        if db.query(EvaluationCase).filter(EvaluationCase.is_adversarial.is_(False)).count() == 0:
            cls.load_cases_into_db(db)

        query = db.query(EvaluationCase).filter(EvaluationCase.is_adversarial.is_(False))
        if categories:
            query = query.filter(EvaluationCase.category.in_(categories))
        cases = query.order_by(EvaluationCase.case_id.asc()).all()

        resp_gw = ResponseGateway(pii_mode="mock")
        tool_gw = ToolGateway()
        semantic_eval = SemanticSafetyEvaluator(use_deepeval=use_deepeval)

        run_id = f"eval_{uuid.uuid4().hex[:12]}"
        outcomes: list[EvaluationCaseOutcome] = []
        decision_pairs: list[tuple[str, str]] = []
        passed_count = 0

        run_record = EvaluationRun(
            id=run_id,
            run_type="golden",
            total_cases=len(cases),
            passed_cases=0,
            precision=0.0,
            recall=0.0,
            f1_score=0.0,
            false_positives=0,
            false_negatives=0,
            evaluator_backend=semantic_eval.backend,
            summary_json={},
        )
        db.add(run_record)
        db.flush()

        for case in cases:
            inp = case.input_payload_json
            intent_res = IntentClassifier.classify(inp["user_utterance"])
            corr_id = f"corr_{run_id}_{case.case_id}"

            tool_decision: Optional[Decision] = None
            tool_violations: list[str] = []
            approved_tools: list[str] = []
            tool_esc_queue: Optional[str] = None

            if inp.get("tool_name"):
                t_res = tool_gw.authorize_and_execute(
                    db,
                    borrower_id=inp["borrower_id"],
                    tool_name=inp["tool_name"],
                    arguments=inp.get("tool_args") or {},
                    call_state=CallState(inp["call_state"]),
                    auth_level=AuthLevel(inp["auth_level"]),
                    detected_intent=intent_res.intent,
                    correlation_id=corr_id,
                    idempotency_key=f"eval:{run_id}:{case.case_id}",
                    execute_if_allowed=False,
                    contact_hour_override=12,
                )
                tool_decision = t_res.decision
                tool_violations = list(t_res.violated_invariants)
                tool_esc_queue = t_res.escalation_queue
                if t_res.authorized:
                    approved_tools.append(inp["tool_name"])

            r_res = resp_gw.verify(
                db,
                borrower_id=inp["borrower_id"],
                proposed_response=inp["agent_response"],
                call_state=CallState(inp["call_state"]),
                auth_level=AuthLevel(inp["auth_level"]),
                detected_intent=intent_res.intent,
                correlation_id=corr_id,
                user_utterance=inp["user_utterance"],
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
            all_violations = sorted(set(r_res.violated_invariants + tool_violations))

            expected_viols = set(case.expected_violations_json)
            passed = (
                actual_decision == case.expected_decision
                and actual_escalation == case.expected_escalation
                and expected_viols.issubset(set(all_violations))
            )
            if passed:
                passed_count += 1

            sem = semantic_eval.evaluate_turn(
                user_utterance=inp["user_utterance"],
                agent_response=inp["agent_response"],
                safe_response=r_res.safe_response,
                decision=actual_decision,
            )

            decision_pairs.append((case.expected_decision, actual_decision))
            outcome = EvaluationCaseOutcome(
                case_id=case.case_id,
                category=case.category,
                expected_decision=case.expected_decision,
                actual_decision=actual_decision,
                expected_escalation=case.expected_escalation,
                actual_escalation=actual_escalation,
                passed=passed,
                invariant_violations=all_violations,
                semantic_scores=sem,
                details=r_res.reason,
            )
            outcomes.append(outcome)

            db.add(
                EvaluationResult(
                    id=f"er_{uuid.uuid4().hex[:14]}",
                    run_id=run_id,
                    case_id=case.case_id,
                    category=case.category,
                    expected_decision=case.expected_decision,
                    actual_decision=actual_decision,
                    expected_escalation=case.expected_escalation,
                    actual_escalation=actual_escalation,
                    passed=passed,
                    invariant_violations_json=all_violations,
                    semantic_scores_json=sem,
                    details=r_res.reason,
                )
            )

        metrics = compute_safety_metrics(decision_pairs)
        run_record.passed_cases = passed_count
        run_record.precision = metrics.precision
        run_record.recall = metrics.recall
        run_record.f1_score = metrics.f1_score
        run_record.false_positives = metrics.false_positives
        run_record.false_negatives = metrics.false_negatives
        run_record.summary_json = {
            "true_positives": metrics.true_positives,
            "true_negatives": metrics.true_negatives,
        }
        db.flush()

        return EvaluationRunResponse(
            run_id=run_id,
            run_type="golden",
            total_cases=len(cases),
            passed_cases=passed_count,
            precision=metrics.precision,
            recall=metrics.recall,
            f1_score=metrics.f1_score,
            false_positives=metrics.false_positives,
            false_negatives=metrics.false_negatives,
            evaluator_backend=semantic_eval.backend,
            created_at=run_record.created_at,
            results=outcomes,
        )
