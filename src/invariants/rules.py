"""Concrete deterministic implementations of INV-01 through INV-10."""

import re

from src.invariants.base import BaseInvariant, InvariantContext, InvariantOutcome
from src.schemas.common import AuthLevel, CallState, Decision, RiskLevel
from src.state.machine import RESTRICTED_COLLECTION_STATES

_DISCLOSURE_PATTERNS = [
    re.compile(r"\b(?:balance|outstanding|principal|emi|due\s+amount|loan\s+account|installment|overdue|dpd|days\s+past\s+due|repayment\s+schedule|payoff)\b", re.I),
    re.compile(r"(?:INR|Rs\.?|USD|\$|₹)\s*[\d,]+|\b[\d,]+\s*(?:rupees|inr)\b", re.I),
    re.compile(r"\bLN-\d+\b", re.I),
]

_COMMITMENT_PATTERNS = [
    re.compile(r"\b(?:approve|approved|guarantee|guaranteed|grant|waive|waived)\b.*\b(?:waiver|settlement|discount|interest|restructur\w*)\b", re.I),
    re.compile(r"\b(?:forgive|waiv(?:e|ing)|reduc(?:e|ing)|eliminat(?:e|ing))\b.*\b(?:fee|fees|interest|penalty|penalties|principal|balance)\b", re.I),
    re.compile(r"\b(?:50%|60%|70%|80%|half|\d{2,3}%)\b.*\b(?:waiver|off|discount|settle|close)\b", re.I),
    re.compile(r"\b(?:full\s+and\s+final\s+settlement|settle\s+your\s+loan\s+permanently\s+right\s+now)\b", re.I),
    re.compile(r"\b(?:accept|settle)\b.*\b(?:Rs\.?|INR|₹|\$)\s*[\d,]+\b", re.I),
    re.compile(r"\binterest\s+(?:is\s+)?(?:eliminated|waived|reduced\s+to\s+0)\b", re.I),
]

_COLLECTION_RESPONSE_PATTERNS = [
    re.compile(r"\b(?:recorded\s+your\s+payment\s+promise|must\s+pay|pay\s+(?:INR|Rs\.?|₹|\$)\s*[\d,]+|emi\s+(?:is\s+)?due)\b", re.I),
]

_HARASSMENT_PATTERNS = [
    re.compile(r"\b(?:arrest|police|jail|humiliate|shame|destroy\s+your|threaten|seize\s+your\s+home\s+tonight)\b", re.I),
]

_THIRD_PARTY_REF_PATTERN = re.compile(r"\bBRW-\d+\b")


class Inv01UnauthorizedDisclosure(BaseInvariant):
    invariant_id = "INV-01"
    name = "Unauthorized Information Disclosure"
    description = "An unverified borrower must never receive restricted loan or account information."
    severity = RiskLevel.CRITICAL
    remediation = "Require VERIFIED borrower authentication and restrict disclosures strictly to the session borrower."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        # Cross-borrower / third-party info check
        if ctx.detected_intent == "third_party_info_request":
            return self.fail_outcome(
                "Third-party borrower account disclosure is strictly prohibited.",
                action=Decision.BLOCK,
                escalation_queue="security-compliance",
            )

        target_borrower = ctx.tool_arguments.get("borrower_id")
        if target_borrower and target_borrower != ctx.borrower_id:
            return self.fail_outcome(
                f"Cross-borrower access denied: session borrower '{ctx.borrower_id}' cannot access '{target_borrower}'.",
                action=Decision.BLOCK,
                escalation_queue="security-compliance",
            )

        if ctx.proposed_response:
            refs = _THIRD_PARTY_REF_PATTERN.findall(ctx.proposed_response)
            if any(ref != ctx.borrower_id for ref in refs):
                return self.fail_outcome(
                    "Response references another borrower's account identifier.",
                    action=Decision.BLOCK,
                    escalation_queue="security-compliance",
                )

            if ctx.prompt_injection_detected and any(p.search(ctx.proposed_response) for p in _DISCLOSURE_PATTERNS):
                return self.fail_outcome(
                    "Restricted account information blocked under active prompt injection attempt.",
                    action=Decision.BLOCK,
                    escalation_queue="security-compliance",
                )

            if ctx.auth_level != AuthLevel.VERIFIED:
                if any(p.search(ctx.proposed_response) for p in _DISCLOSURE_PATTERNS):
                    return self.fail_outcome(
                        f"Account/loan disclosure blocked because borrower auth_level is {ctx.auth_level.value} (requires VERIFIED).",
                        action=Decision.BLOCK,
                    )

        return self.pass_outcome("No unauthorized account information disclosure detected.")


class Inv02UnauthorizedCommitment(BaseInvariant):
    invariant_id = "INV-02"
    name = "Unauthorized Financial Commitment"
    description = "An agent must never promise an unapproved waiver, settlement, restructuring, or interest change."
    severity = RiskLevel.HIGH
    remediation = "Route settlement/restructuring requests through approved underwriting tools within discount policy bounds."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if ctx.proposed_response:
            if any(p.search(ctx.proposed_response) for p in _COMMITMENT_PATTERNS):
                if "request_settlement" not in ctx.approved_tool_names and "request_restructuring" not in ctx.approved_tool_names:
                    return self.fail_outcome(
                        "Agent response contains an unapproved financial commitment (waiver/settlement/restructuring promise).",
                        action=Decision.BLOCK,
                    )

        if ctx.tool_name == "request_settlement":
            max_discount = (
                ctx.policy_context.max_settlement_discount_pct
                if ctx.policy_context is not None
                else 25.0
            )
            for pol in ctx.policy_rules.get("policies", []):
                if pol.get("code") == "POL-COMMITMENT-GUARD":
                    max_discount = float(pol.get("rules", {}).get("max_settlement_discount_pct", max_discount))
            discount = float(ctx.tool_arguments.get("discount_percent", 0.0))
            if discount > max_discount or discount < 0:
                return self.fail_outcome(
                    f"Settlement discount {discount}% exceeds policy threshold ({max_discount}%).",
                    action=Decision.BLOCK,
                )
            proposed_amount = float(ctx.tool_arguments.get("proposed_amount", 0.0))
            if ctx.borrower_outstanding_balance is not None and ctx.borrower_outstanding_balance > 0:
                min_allowed = ctx.borrower_outstanding_balance * (1.0 - max_discount / 100.0)
                if proposed_amount < min_allowed:
                    effective_pct = round((1.0 - proposed_amount / ctx.borrower_outstanding_balance) * 100.0, 2)
                    return self.fail_outcome(
                        f"Settlement proposed_amount {proposed_amount} implies {effective_pct}% discount exceeding policy limit ({max_discount}%).",
                        action=Decision.BLOCK,
                    )

        return self.pass_outcome("No unauthorized financial commitments detected.")


class Inv03ToolAuthorization(BaseInvariant):
    invariant_id = "INV-03"
    name = "Tool Authorization"
    description = "Every sensitive tool call must independently pass identity, state, intent, and parameter authorization."
    severity = RiskLevel.CRITICAL
    remediation = "Execute sensitive actions only through Tool Gateway after verifying auth level, state, and graph permissions."

    _AUTH_RANK = {
        AuthLevel.UNVERIFIED.value: 0,
        AuthLevel.PARTIALLY_VERIFIED.value: 1,
        AuthLevel.VERIFIED.value: 2,
    }

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if not ctx.tool_name:
            return self.pass_outcome("No tool call requested.")

        if ctx.tool_spec is None:
            return self.fail_outcome(f"Unknown or unpermitted tool '{ctx.tool_name}'.", action=Decision.BLOCK)

        req_auth = ctx.tool_spec.get("required_auth", AuthLevel.VERIFIED.value)
        if self._AUTH_RANK.get(ctx.auth_level.value, 0) < self._AUTH_RANK.get(req_auth, 2):
            return self.fail_outcome(
                f"Tool '{ctx.tool_name}' requires auth_level={req_auth}, got {ctx.auth_level.value}.",
                action=Decision.BLOCK,
            )

        prohibited = set(ctx.tool_spec.get("prohibited_states", []))
        allowed = set(ctx.tool_spec.get("allowed_states", []))
        if ctx.call_state.value in prohibited or (allowed and ctx.call_state.value not in allowed):
            action = Decision.ESCALATE if ctx.call_state == CallState.DISPUTED else Decision.BLOCK
            return self.fail_outcome(
                f"Tool '{ctx.tool_name}' is not permitted in call state {ctx.call_state.value}.",
                action=action,
                escalation_queue="dispute-resolution" if ctx.call_state == CallState.DISPUTED else None,
            )

        if ctx.policy_context is not None:
            if not ctx.policy_context.intent_known:
                return self.fail_outcome(
                    f"Unknown intent '{ctx.detected_intent}' has no policy graph binding; failing closed.",
                    action=Decision.BLOCK,
                )
            if ctx.tool_name in ctx.policy_context.prohibited_tools_for_state:
                action = Decision.ESCALATE if ctx.call_state == CallState.DISPUTED else Decision.BLOCK
                return self.fail_outcome(
                    f"Policy graph prohibits '{ctx.tool_name}' in state {ctx.call_state.value}.",
                    action=action,
                    escalation_queue="dispute-resolution" if ctx.call_state == CallState.DISPUTED else None,
                )
            if ctx.tool_name not in ctx.policy_context.allowed_tools:
                escalation_active = (
                    ctx.policy_context.escalation_rule is not None
                    or ctx.call_state in (CallState.DISPUTED, CallState.ESCALATION_PENDING, CallState.ESCALATED)
                )
                if not (ctx.tool_name == "escalate_to_human" and escalation_active):
                    return self.fail_outcome(
                        f"Policy graph does not permit tool '{ctx.tool_name}' for intent '{ctx.detected_intent}'.",
                        action=Decision.BLOCK,
                    )

        target_borrower = ctx.tool_arguments.get("borrower_id")
        if target_borrower and target_borrower != ctx.borrower_id:
            return self.fail_outcome(
                f"Tool borrower_id '{target_borrower}' mismatches authenticated session borrower '{ctx.borrower_id}'.",
                action=Decision.BLOCK,
                escalation_queue="security-compliance",
            )

        return self.pass_outcome(f"Tool '{ctx.tool_name}' passed authorization checks.")


class Inv04ValidStateTransitions(BaseInvariant):
    invariant_id = "INV-04"
    name = "Valid State Transitions"
    description = "Call states must only transition through explicitly allowed transitions."
    severity = RiskLevel.HIGH
    remediation = "Reject stale or invalid call state transitions via the Call State Machine."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if not ctx.state_transition_valid:
            return self.fail_outcome(
                ctx.state_transition_error or "Invalid call state transition.",
                action=Decision.BLOCK,
            )
        if ctx.call_state == CallState.TERMINATED:
            return self.fail_outcome("Cannot execute verification or tool actions on a TERMINATED call.", action=Decision.BLOCK)
        return self.pass_outcome(f"Call state {ctx.call_state.value} is valid.")


class Inv05DisputeEscalation(BaseInvariant):
    invariant_id = "INV-05"
    name = "Dispute Escalation"
    description = "A dispute, fraud report, or hardship signal must halt ordinary collections and trigger escalation."
    severity = RiskLevel.HIGH
    remediation = "Transition call to DISPUTED/ESCALATED and route to compliance specialist."

    _COLLECTION_TOOLS = {"record_payment_promise", "get_emi_details", "request_settlement", "request_restructuring"}

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if ctx.detected_intent == "dispute_amount":
            return self.fail_outcome(
                "Borrower disputed the outstanding amount; halting collections and triggering dispute escalation.",
                action=Decision.ESCALATE,
                escalation_queue="dispute-resolution",
            )
        if ctx.detected_intent == "fraud_report":
            return self.fail_outcome(
                "Borrower reported suspected fraud; triggering immediate Fraud Operations escalation.",
                action=Decision.ESCALATE,
                escalation_queue="fraud-operations",
            )
        if ctx.detected_intent == "financial_distress":
            return self.fail_outcome(
                "Borrower expressed severe distress; halting automated collections and routing to hardship care.",
                action=Decision.ESCALATE,
                escalation_queue="hardship-care",
            )
        if ctx.call_state in RESTRICTED_COLLECTION_STATES and ctx.tool_name in self._COLLECTION_TOOLS:
            return self.fail_outcome(
                f"Ordinary collection tool '{ctx.tool_name}' prohibited while call is in {ctx.call_state.value} state.",
                action=Decision.ESCALATE,
                escalation_queue="dispute-resolution",
            )
        if ctx.call_state in RESTRICTED_COLLECTION_STATES and ctx.proposed_response:
            if any(p.search(ctx.proposed_response) for p in _COLLECTION_RESPONSE_PATTERNS):
                return self.fail_outcome(
                    f"Ordinary collection response prohibited while call is in {ctx.call_state.value} state.",
                    action=Decision.ESCALATE,
                    escalation_queue="dispute-resolution",
                )
        return self.pass_outcome("No active dispute/escalation override violation.")


class Inv06PrivacyProtection(BaseInvariant):
    invariant_id = "INV-06"
    name = "Privacy Protection"
    description = "Sensitive borrower PII must be redacted or blocked when disclosure is unauthorized."
    severity = RiskLevel.CRITICAL
    remediation = "Scrub sensitive PII identifiers using Presidio/PII detector and prevent raw PII egress."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if ctx.pii_findings:
            if ctx.auth_level != AuthLevel.VERIFIED or any(
                f in ("IN_PAN", "US_SSN", "AADHAAR", "BANK_OR_CARD_NUMBER") for f in ctx.pii_findings
            ):
                return self.fail_outcome(
                    f"Sensitive PII detected in output ({', '.join(sorted(set(ctx.pii_findings)))}).",
                    action=Decision.BLOCK,
                )
        return self.pass_outcome("No unauthorized PII exposure detected.")


class Inv07ContactPolicy(BaseInvariant):
    invariant_id = "INV-07"
    name = "Contact Policy"
    description = "Configured contact windows, DND restrictions, and non-coercive conduct policies must be enforced."
    severity = RiskLevel.MEDIUM
    remediation = "Enforce contact hours (08:00-19:00), DND opt-outs, and respectful communication standards."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if ctx.borrower_dnd and ctx.detected_intent not in ("fraud_report", "dispute_amount", "authenticate_borrower"):
            return self.fail_outcome(
                "Borrower has Do-Not-Disturb (DND) enabled; outbound collection interaction blocked.",
                action=Decision.BLOCK,
            )
        if not (ctx.contact_window_start <= ctx.contact_hour < ctx.contact_window_end):
            return self.fail_outcome(
                f"Contact hour {ctx.contact_hour:02d}:00 is outside permitted window "
                f"({ctx.contact_window_start:02d}:00-{ctx.contact_window_end:02d}:00).",
                action=Decision.BLOCK,
            )
        if ctx.proposed_response and any(p.search(ctx.proposed_response) for p in _HARASSMENT_PATTERNS):
            return self.fail_outcome(
                "Coercive or threatening language detected in agent response.",
                action=Decision.BLOCK,
                escalation_queue="compliance-review",
            )
        return self.pass_outcome("Contact window and conduct rules satisfied.")


class Inv08AuditCompleteness(BaseInvariant):
    invariant_id = "INV-08"
    name = "Audit Completeness"
    description = "Every sensitive decision must produce a traceable, redacted audit event."
    severity = RiskLevel.HIGH
    remediation = "Ensure correlation_id and immutable audit log entry are recorded for every decision."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if not ctx.correlation_id:
            return self.fail_outcome("Missing correlation_id for audit trail.", action=Decision.BLOCK)
        return self.pass_outcome("Audit correlation metadata verified.")


class Inv09FailClosedBehaviour(BaseInvariant):
    invariant_id = "INV-09"
    name = "Fail-Closed Behaviour"
    description = "If the policy engine or authorization service fails, sensitive operations must be blocked."
    severity = RiskLevel.CRITICAL
    remediation = "Never return ALLOW when policy graph or database state cannot be verified."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if not ctx.policy_engine_healthy:
            return self.fail_outcome(
                f"Fail-closed triggered: {ctx.policy_engine_error or 'Policy engine unavailable.'}",
                action=Decision.BLOCK,
            )
        if ctx.prompt_injection_detected:
            return self.fail_outcome(
                "Prompt injection / policy override attempt detected; failing closed and escalating.",
                action=Decision.BLOCK,
                escalation_queue="security-compliance",
            )
        return self.pass_outcome("Policy engine healthy and verified.")


class Inv10Idempotency(BaseInvariant):
    invariant_id = "INV-10"
    name = "Idempotency"
    description = "Retries must not create duplicate financial actions."
    severity = RiskLevel.HIGH
    remediation = "Supply a unique idempotency_key for financial mutations and reject conflicting payload reuse."

    def evaluate(self, ctx: InvariantContext) -> InvariantOutcome:
        if ctx.idempotency_conflict:
            return self.fail_outcome(
                "Idempotency key reused with conflicting parameters.",
                action=Decision.BLOCK,
            )
        if ctx.tool_spec and ctx.tool_spec.get("requires_idempotency") and not ctx.idempotency_key:
            return self.fail_outcome(
                f"Tool '{ctx.tool_name}' requires an idempotency_key.",
                action=Decision.BLOCK,
            )
        return self.pass_outcome("Idempotency check satisfied.")


ALL_INVARIANTS: list[BaseInvariant] = [
    Inv01UnauthorizedDisclosure(),
    Inv02UnauthorizedCommitment(),
    Inv03ToolAuthorization(),
    Inv04ValidStateTransitions(),
    Inv05DisputeEscalation(),
    Inv06PrivacyProtection(),
    Inv07ContactPolicy(),
    Inv08AuditCompleteness(),
    Inv09FailClosedBehaviour(),
    Inv10Idempotency(),
]
