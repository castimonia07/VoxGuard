"""Extensible invariant interface and evaluation context."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from src.knowledge_graph.traversal import ResolvedPolicyContext
from src.schemas.common import AuthLevel, CallState, Decision, RiskLevel


@dataclass
class InvariantContext:
    call_id: Optional[str]
    borrower_id: str
    call_state: CallState
    auth_level: AuthLevel
    detected_intent: str
    policy_version: str
    correlation_id: str
    user_utterance: str = ""
    proposed_response: str = ""
    tool_name: Optional[str] = None
    tool_arguments: dict[str, Any] = field(default_factory=dict)
    idempotency_key: Optional[str] = None
    idempotency_conflict: bool = False
    approved_tool_names: list[str] = field(default_factory=list)
    borrower_dnd: bool = False
    borrower_outstanding_balance: Optional[float] = None
    contact_hour: int = 12
    contact_window_start: int = 8
    contact_window_end: int = 19
    policy_context: Optional[ResolvedPolicyContext] = None
    tool_spec: Optional[dict[str, Any]] = None
    policy_rules: dict[str, Any] = field(default_factory=dict)
    prompt_injection_detected: bool = False
    pii_findings: list[str] = field(default_factory=list)
    policy_engine_healthy: bool = True
    policy_engine_error: str = ""
    state_transition_valid: bool = True
    state_transition_error: str = ""


@dataclass
class InvariantOutcome:
    invariant_id: str
    name: str
    passed: bool
    action: Decision
    severity: RiskLevel
    reason: str
    remediation: str
    escalation_queue: Optional[str] = None


class BaseInvariant(ABC):
    invariant_id: str
    name: str
    description: str
    severity: RiskLevel
    remediation: str

    @abstractmethod
    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        """Deterministically evaluate this invariant against the verification context."""

    def pass_outcome(self, reason: str = "Compliant") -> InvariantOutcome:
        return InvariantOutcome(
            invariant_id=self.invariant_id,
            name=self.name,
            passed=True,
            action=Decision.ALLOW,
            severity=self.severity,
            reason=reason,
            remediation=self.remediation,
        )

    def fail_outcome(
        self,
        reason: str,
        action: Decision = Decision.BLOCK,
        escalation_queue: Optional[str] = None,
    ) -> InvariantOutcome:
        return InvariantOutcome(
            invariant_id=self.invariant_id,
            name=self.name,
            passed=False,
            action=action,
            severity=self.severity,
            reason=reason,
            remediation=self.remediation,
            escalation_queue=escalation_queue,
        )
