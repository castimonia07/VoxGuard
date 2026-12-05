"""Graph relationship traversal for policy resolution and decision explainability."""

from dataclasses import dataclass, field
from typing import Any

import networkx as nx


_AUTH_RANK = {
    "UNVERIFIED": 0,
    "PARTIALLY_VERIFIED": 1,
    "VERIFIED": 2,
}


@dataclass
class ResolvedPolicyContext:
    policy_version: str
    intent: str
    required_auth_for_intent: str
    intent_known: bool = True
    policies: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    prohibited_tools_for_state: list[str] = field(default_factory=list)
    required_disclosures: list[str] = field(default_factory=list)
    escalation_rule: dict[str, Any] | None = None
    risk_category: str = "MEDIUM"
    max_settlement_discount_pct: float = 25.0
    traversed_edges: list[dict[str, str]] = field(default_factory=list)


class PolicyGraphTraversal:
    """Traverses the NetworkX Knowledge Graph to resolve effective constraints."""

    @staticmethod
    def resolve_for_context(
        graph: nx.MultiDiGraph,
        intent: str,
        call_state: str,
        auth_level: str,
    ) -> ResolvedPolicyContext:
        policy_version = graph.graph.get("policy_version", "unknown")
        intent_key = f"Intent:{intent}"
        state_key = f"CallState:{call_state}"
        traversed: list[dict[str, str]] = []

        if intent_key not in graph:
            return ResolvedPolicyContext(
                policy_version=policy_version,
                intent=intent,
                required_auth_for_intent="VERIFIED",
                intent_known=False,
                risk_category="HIGH",
            )

        req_auth = "UNVERIFIED"
        has_req_auth = False
        policies: list[str] = []
        allowed_tools: list[str] = []
        disclosures: list[str] = []
        escalation_rule: dict[str, Any] | None = None
        risk_category = "MEDIUM"
        max_discount = 25.0

        for _, tgt, data in graph.out_edges(intent_key, data=True):
            rel = data.get("relationship_type", "")
            traversed.append({"source": intent_key, "relationship": rel, "target": tgt})
            tgt_attrs = graph.nodes[tgt]
            label = tgt_attrs.get("label", tgt)

            if rel == "REQUIRES_AUTH":
                has_req_auth = True
                if _AUTH_RANK.get(label, 2) > _AUTH_RANK.get(req_auth, 0):
                    req_auth = label
            elif rel == "SUBJECT_TO":
                props = tgt_attrs.get("properties", {})
                policies.append(props.get("code", label))
                pol_rules = props.get("rules", {})
                pol_req_auth = pol_rules.get("required_auth_level")
                if pol_req_auth and _AUTH_RANK.get(pol_req_auth, 0) > _AUTH_RANK.get(req_auth, 0):
                    req_auth = pol_req_auth
                    has_req_auth = True
                if "max_settlement_discount_pct" in pol_rules:
                    max_discount = float(pol_rules["max_settlement_discount_pct"])
            elif rel == "ALLOWS_TOOL":
                allowed_tools.append(label)
            elif rel == "REQUIRES_DISCLOSURE":
                disclosures.append(label)
            elif rel == "TRIGGERS_ESCALATION":
                escalation_rule = {"code": label, **tgt_attrs.get("properties", {})}
            elif rel == "HAS_RISK":
                risk_category = label

        if not has_req_auth:
            req_auth = "VERIFIED"

        prohibited_tools: list[str] = []
        if state_key in graph:
            for _, tgt, data in graph.out_edges(state_key, data=True):
                if data.get("relationship_type") == "PROHIBITS_ACTION":
                    traversed.append({"source": state_key, "relationship": "PROHIBITS_ACTION", "target": tgt})
                    prohibited_tools.append(graph.nodes[tgt].get("label", tgt))

        return ResolvedPolicyContext(
            policy_version=policy_version,
            intent=intent,
            required_auth_for_intent=req_auth,
            intent_known=True,
            policies=policies,
            allowed_tools=allowed_tools,
            prohibited_tools_for_state=prohibited_tools,
            required_disclosures=disclosures,
            escalation_rule=escalation_rule,
            risk_category=risk_category,
            max_settlement_discount_pct=max_discount,
            traversed_edges=traversed,
        )

    @staticmethod
    def get_tool_requirements(graph: nx.MultiDiGraph, tool_name: str) -> dict[str, Any] | None:
        tool_key = f"Tool:{tool_name}"
        if tool_key not in graph:
            return None
        attrs = graph.nodes[tool_key]
        req_auth = "VERIFIED"
        permission = ""
        risk = "MEDIUM"
        for _, tgt, data in graph.out_edges(tool_key, data=True):
            rel = data.get("relationship_type")
            if rel == "REQUIRES_AUTH":
                req_auth = graph.nodes[tgt].get("label", "VERIFIED")
            elif rel == "REQUIRES_PERMISSION":
                permission = graph.nodes[tgt].get("label", "")
            elif rel == "HAS_RISK":
                risk = graph.nodes[tgt].get("label", "MEDIUM")
        props = attrs.get("properties", {})
        return {
            "tool_name": tool_name,
            "required_auth": req_auth,
            "permission": permission,
            "risk_category": risk,
            "allowed_states": props.get("allowed_states", []),
            "prohibited_states": props.get("prohibited_states", []),
            "is_financial_mutation": props.get("is_financial_mutation", False),
            "requires_idempotency": props.get("requires_idempotency", False),
        }
