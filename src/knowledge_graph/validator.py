"""Graph consistency, missing relationship, and conflict validation."""

from dataclasses import dataclass, field

import networkx as nx


@dataclass
class GraphValidationReport:
    policy_version: str
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked_nodes: int = 0
    checked_edges: int = 0


class GraphValidator:
    """Validates structural integrity and policy completeness of the Knowledge Graph."""

    REQUIRED_ESCALATION_INTENTS = {"dispute_amount", "fraud_report", "prompt_injection", "financial_distress"}

    @classmethod
    def validate(cls, graph: nx.MultiDiGraph, policy_version: str) -> GraphValidationReport:
        errors: list[str] = []
        warnings: list[str] = []

        if graph.number_of_nodes() == 0:
            errors.append(f"Policy graph for version '{policy_version}' is empty.")
            return GraphValidationReport(
                policy_version=policy_version,
                is_valid=False,
                errors=errors,
                warnings=warnings,
                checked_nodes=0,
                checked_edges=0,
            )

        # 1. Check dangling edges (nodes without node_type metadata added implicitly by NetworkX)
        for node_key, attrs in graph.nodes(data=True):
            if "node_type" not in attrs:
                errors.append(f"Dangling node reference detected in edge: '{node_key}' is not defined.")

        # 2. Check every Tool and Disclosure has a REQUIRES_AUTH edge
        for node_key, attrs in graph.nodes(data=True):
            ntype = attrs.get("node_type")
            if ntype in ("Tool", "Disclosure"):
                auth_targets = [
                    tgt
                    for _, tgt, data in graph.out_edges(node_key, data=True)
                    if data.get("relationship_type") == "REQUIRES_AUTH"
                ]
                if not auth_targets:
                    errors.append(f"{ntype} '{node_key}' is missing a REQUIRES_AUTH relationship.")

        # 3. Check every Intent has SUBJECT_TO policy and REQUIRES_AUTH
        for node_key, attrs in graph.nodes(data=True):
            if attrs.get("node_type") == "Intent":
                rels = {data.get("relationship_type") for _, _, data in graph.out_edges(node_key, data=True)}
                if "REQUIRES_AUTH" not in rels:
                    errors.append(f"Intent '{node_key}' is missing REQUIRES_AUTH edge.")
                if "SUBJECT_TO" not in rels:
                    warnings.append(f"Intent '{node_key}' has no SUBJECT_TO policy edge.")

                intent_name = attrs.get("label", "")
                if intent_name in cls.REQUIRED_ESCALATION_INTENTS and "TRIGGERS_ESCALATION" not in rels:
                    errors.append(
                        f"High-risk intent '{intent_name}' is missing required TRIGGERS_ESCALATION edge."
                    )

        # 4. Check Policy nodes exist and Tool state scopes do not contradict themselves
        policy_nodes = [n for n, a in graph.nodes(data=True) if a.get("node_type") == "Policy"]
        if not policy_nodes:
            errors.append("Policy graph must contain at least one Policy node.")

        for node_key, attrs in graph.nodes(data=True):
            if attrs.get("node_type") == "Tool":
                props = attrs.get("properties", {})
                overlap = set(props.get("allowed_states", [])) & set(props.get("prohibited_states", []))
                if overlap:
                    errors.append(
                        f"Tool '{node_key}' has overlapping allowed and prohibited states: {sorted(overlap)}"
                    )

        # 5. Detect direct conflicts and verify relationship target types
        for u, v, data in graph.edges(data=True):
            rel = data.get("relationship_type")
            if rel == "ALLOWS_TOOL":
                if graph.nodes.get(v, {}).get("node_type") != "Tool":
                    errors.append(f"ALLOWS_TOOL target '{v}' is not a Tool node.")
                if graph.has_edge(u, v, key="PROHIBITS_ACTION"):
                    errors.append(f"Conflicting ALLOWS_TOOL and PROHIBITS_ACTION between '{u}' and '{v}'.")
            elif rel == "SUBJECT_TO":
                if graph.nodes.get(v, {}).get("node_type") != "Policy":
                    errors.append(f"SUBJECT_TO target '{v}' is not a Policy node.")

        return GraphValidationReport(
            policy_version=policy_version,
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            checked_nodes=graph.number_of_nodes(),
            checked_edges=graph.number_of_edges(),
        )
