"""Central deterministic invariant engine orchestrating INV-01 through INV-10."""

import time
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from src.database.models import Invariant, InvariantResultRecord
from src.invariants.base import InvariantContext, InvariantOutcome
from src.invariants.rules import ALL_INVARIANTS
from src.schemas.common import Decision, DecisionRecord, InvariantResultSchema, RiskLevel

_RISK_ORDER = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.CRITICAL: 3,
}

_SEEDED_DB_URLS: set[str] = set()


class InvariantEngine:
    """Evaluates all deterministic safety invariants and guarantees fail-closed outcomes."""

    @staticmethod
    def ensure_invariants_seeded(db: Session) -> None:
        db_url = str(db.get_bind().url)
        if db_url in _SEEDED_DB_URLS:
            return
        if db.query(Invariant).count() >= len(ALL_INVARIANTS):
            _SEEDED_DB_URLS.add(db_url)
            return
        for inv in ALL_INVARIANTS:
            existing = db.get(Invariant, inv.invariant_id)
            if existing is None:
                db.add(
                    Invariant(
                        id=inv.invariant_id,
                        name=inv.name,
                        description=inv.description,
                        severity=inv.severity.value,
                        remediation=inv.remediation,
                        enabled=True,
                    )
                )
        db.flush()
        _SEEDED_DB_URLS.add(db_url)

    @staticmethod
    def evaluate(db: Session, ctx: InvariantContext, persist: bool = True) -> DecisionRecord:
        decision_id = f"dec_{uuid.uuid4().hex[:14]}"
        results: list[InvariantResultSchema] = []
        violated_ids: list[str] = []
        block_reasons: list[str] = []
        escalate_reasons: list[str] = []
        highest_risk = RiskLevel.LOW
        escalation_queue: str | None = None

        has_block = False
        has_escalate = False

        try:
            for inv in ALL_INVARIANTS:
                t0 = time.perf_counter()
                outcome: InvariantOutcome = inv.evaluate(ctx)
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

                results.append(
                    InvariantResultSchema(
                        invariant_id=outcome.invariant_id,
                        name=outcome.name,
                        passed=outcome.passed,
                        action=outcome.action,
                        severity=outcome.severity,
                        reason=outcome.reason,
                        remediation=outcome.remediation,
                        latency_ms=elapsed_ms,
                    )
                )

                if not outcome.passed:
                    violated_ids.append(outcome.invariant_id)
                    if _RISK_ORDER[outcome.severity] > _RISK_ORDER[highest_risk]:
                        highest_risk = outcome.severity
                    if outcome.escalation_queue and escalation_queue is None:
                        escalation_queue = outcome.escalation_queue

                    if outcome.action == Decision.BLOCK:
                        has_block = True
                        block_reasons.append(f"[{outcome.invariant_id}] {outcome.reason}")
                    elif outcome.action == Decision.ESCALATE:
                        has_escalate = True
                        escalate_reasons.append(f"[{outcome.invariant_id}] {outcome.reason}")

                if persist:
                    db.add(
                        InvariantResultRecord(
                            id=f"ir_{uuid.uuid4().hex[:14]}",
                            decision_id=decision_id,
                            call_id=ctx.call_id,
                            invariant_id=outcome.invariant_id,
                            passed=outcome.passed,
                            action=outcome.action.value,
                            severity=outcome.severity.value,
                            reason=outcome.reason,
                            policy_version=ctx.policy_version,
                            latency_ms=elapsed_ms,
                        )
                    )

            if persist:
                db.flush()

        except Exception as exc:
            # INV-09 Fail-Closed: Never return ALLOW if invariant evaluation throws
            return DecisionRecord(
                decision_id=decision_id,
                call_id=ctx.call_id,
                decision=Decision.BLOCK,
                policy_version=ctx.policy_version,
                decision_reason=f"[INV-09] Fail-closed due to verification exception: {type(exc).__name__}",
                risk_level=RiskLevel.CRITICAL,
                invariant_results=results,
                violated_invariants=["INV-09"],
                escalation_queue="security-compliance",
                timestamp=datetime.now(timezone.utc),
            )

        # Priority: For disputes/fraud/distress without hard security/auth blocks on a response,
        # or if INV-05 triggered ESCALATE and there's no BLOCK overriding it:
        if has_block:
            final_decision = Decision.BLOCK
            reason = "; ".join(block_reasons + escalate_reasons)
        elif has_escalate:
            final_decision = Decision.ESCALATE
            reason = "; ".join(escalate_reasons)
        else:
            final_decision = Decision.ALLOW
            reason = "All deterministic safety invariants satisfied."

        # Note: if INV-05 escalated and no INV-01/02/06/09 security block occurred, keep ESCALATE even if INV-03 also flagged DISPUTED state
        if has_escalate and not any(v in violated_ids for v in ("INV-01", "INV-02", "INV-06", "INV-07", "INV-09", "INV-10")):
            if ctx.detected_intent in ("dispute_amount", "fraud_report", "financial_distress"):
                final_decision = Decision.ESCALATE

        return DecisionRecord(
            decision_id=decision_id,
            call_id=ctx.call_id,
            decision=final_decision,
            policy_version=ctx.policy_version,
            decision_reason=reason,
            risk_level=highest_risk,
            invariant_results=results,
            violated_invariants=violated_ids,
            escalation_queue=escalation_queue,
            timestamp=datetime.now(timezone.utc),
        )
