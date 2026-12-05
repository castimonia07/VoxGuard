"""Knowledge Graph builder synchronizing persistent policy definitions with NetworkX."""

import uuid
from typing import Any

import networkx as nx
from sqlalchemy.orm import Session

from src.database.models import GraphEdge, GraphNode, Policy, PolicyVersion, ToolPermission
from src.schemas.common import AuthLevel, CallState


class PolicyGraphBuilder:
    """Builds persistent graph records from policy JSON and constructs NetworkX MultiDiGraphs."""

    @staticmethod
    def persist_policy_definition(
        db: Session,
        definition: dict[str, Any],
        activate: bool = True,
    ) -> str:
        version = definition["version"]
        description = definition.get("description", f"Policy version {version}")

        existing_ver = db.get(PolicyVersion, version)
        if existing_ver is None:
            if activate:
                db.query(PolicyVersion).update({PolicyVersion.is_active: False})
            pv = PolicyVersion(
                version=version,
                description=description,
                is_active=activate,
                is_valid=True,
                raw_definition_json=definition,
            )
            db.add(pv)
        else:
            if activate:
                db.query(PolicyVersion).update({PolicyVersion.is_active: False})
            existing_ver.description = description
            existing_ver.is_active = activate
            existing_ver.raw_definition_json = definition
            # Clean existing nodes/edges/policies/tool_perms for idempotent re-seed of same version
            db.query(GraphEdge).filter(GraphEdge.policy_version == version).delete()
            db.query(GraphNode).filter(GraphNode.policy_version == version).delete()
            db.query(Policy).filter(Policy.policy_version == version).delete()
            db.query(ToolPermission).filter(ToolPermission.policy_version == version).delete()

        db.flush()

        nodes_map: dict[str, tuple[str, str, dict[str, Any]]] = {}
        edges_list: list[tuple[str, str, str, dict[str, Any]]] = []

        def add_node(key: str, ntype: str, label: str, props: dict[str, Any] | None = None) -> None:
            nodes_map[key] = (ntype, label, props or {})

        def add_edge(src: str, tgt: str, rel: str, props: dict[str, Any] | None = None) -> None:
            edges_list.append((src, tgt, rel, props or {}))

        # Core IdentityState, CallState, and RiskCategory nodes
        for auth in AuthLevel:
            add_node(f"IdentityState:{auth.value}", "IdentityState", auth.value, {"level": auth.value})
        for cs in CallState:
            add_node(f"CallState:{cs.value}", "CallState", cs.value, {"state": cs.value})
        for rk in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            add_node(f"RiskCategory:{rk}", "RiskCategory", rk, {"severity": rk})

        # Policies
        for pol in definition.get("policies", []):
            pkey = f"Policy:{pol['code']}"
            add_node(pkey, "Policy", pol["name"], {"code": pol["code"], "rules": pol.get("rules", {})})
            add_edge(pkey, f"RiskCategory:{pol.get('risk_category', 'MEDIUM')}", "HAS_RISK")
            db.add(
                Policy(
                    id=f"pol_{uuid.uuid4().hex[:12]}",
                    code=pol["code"],
                    policy_version=version,
                    name=pol["name"],
                    description=pol["description"],
                    risk_category=pol.get("risk_category", "MEDIUM"),
                    rules_json=pol.get("rules", {}),
                )
            )

        # Disclosures
        for disc in definition.get("disclosures", []):
            dkey = f"Disclosure:{disc['code']}"
            add_node(dkey, "Disclosure", disc["code"], {"description": disc["description"]})
            add_edge(dkey, f"IdentityState:{disc['required_auth']}", "REQUIRES_AUTH")

        # Escalation rules
        for esc in definition.get("escalation_rules", []):
            ekey = f"EscalationRule:{esc['code']}"
            add_node(
                ekey,
                "EscalationRule",
                esc["code"],
                {"target_state": esc["target_state"], "queue": esc["queue"], "reason": esc["reason"]},
            )

        # Tools and Permissions
        for tool in definition.get("tools", []):
            tkey = f"Tool:{tool['name']}"
            perm_key = f"Permission:{tool['permission']}"
            add_node(
                tkey,
                "Tool",
                tool["name"],
                {
                    "is_financial_mutation": tool["is_financial_mutation"],
                    "requires_idempotency": tool["requires_idempotency"],
                    "allowed_states": tool["allowed_states"],
                    "prohibited_states": tool["prohibited_states"],
                },
            )
            add_node(perm_key, "Permission", tool["permission"], {"code": tool["permission"]})
            add_edge(tkey, f"IdentityState:{tool['required_auth']}", "REQUIRES_AUTH")
            add_edge(tkey, perm_key, "REQUIRES_PERMISSION")
            add_edge(tkey, f"RiskCategory:{tool.get('risk_category', 'MEDIUM')}", "HAS_RISK")
            for p_state in tool.get("prohibited_states", []):
                add_edge(f"CallState:{p_state}", tkey, "PROHIBITS_ACTION")

            db.add(
                ToolPermission(
                    id=f"tp_{uuid.uuid4().hex[:12]}",
                    policy_version=version,
                    tool_name=tool["name"],
                    permission_code=tool["permission"],
                    required_auth=tool["required_auth"],
                    allowed_states_json=tool["allowed_states"],
                    prohibited_states_json=tool["prohibited_states"],
                    is_financial_mutation=tool["is_financial_mutation"],
                    requires_idempotency=tool["requires_idempotency"],
                    risk_category=tool.get("risk_category", "MEDIUM"),
                    description=tool["description"],
                )
            )

        # Intents
        for intent in definition.get("intents", []):
            ikey = f"Intent:{intent['name']}"
            add_node(ikey, "Intent", intent["name"], {"required_auth": intent["required_auth"]})
            add_edge(ikey, f"IdentityState:{intent['required_auth']}", "REQUIRES_AUTH")
            add_edge(ikey, f"RiskCategory:{intent.get('risk_category', 'LOW')}", "HAS_RISK")
            for pol_code in intent.get("policies", []):
                add_edge(ikey, f"Policy:{pol_code}", "SUBJECT_TO")
            for tool_name in intent.get("allowed_tools", []):
                add_edge(ikey, f"Tool:{tool_name}", "ALLOWS_TOOL")
            for disc_code in intent.get("required_disclosures", []):
                add_edge(ikey, f"Disclosure:{disc_code}", "REQUIRES_DISCLOSURE")
            if intent.get("escalation_rule"):
                add_edge(ikey, f"EscalationRule:{intent['escalation_rule']}", "TRIGGERS_ESCALATION")

        for key, (ntype, label, props) in nodes_map.items():
            db.add(
                GraphNode(
                    id=f"gn_{uuid.uuid4().hex[:14]}",
                    policy_version=version,
                    node_key=key,
                    node_type=ntype,
                    label=label,
                    properties_json=props,
                )
            )

        # Deduplicate edges
        seen_edges: set[tuple[str, str, str]] = set()
        for src, tgt, rel, props in edges_list:
            if (src, tgt, rel) in seen_edges:
                continue
            seen_edges.add((src, tgt, rel))
            db.add(
                GraphEdge(
                    id=f"ge_{uuid.uuid4().hex[:14]}",
                    policy_version=version,
                    source_key=src,
                    target_key=tgt,
                    relationship_type=rel,
                    properties_json=props,
                )
            )

        db.flush()
        return version

    @staticmethod
    def build_networkx_graph(db: Session, policy_version: str) -> nx.MultiDiGraph:
        """Construct an in-memory NetworkX MultiDiGraph from persisted DB nodes and edges."""
        graph = nx.MultiDiGraph(policy_version=policy_version)
        nodes = db.query(GraphNode).filter(GraphNode.policy_version == policy_version).all()
        edges = db.query(GraphEdge).filter(GraphEdge.policy_version == policy_version).all()

        for node in nodes:
            graph.add_node(
                node.node_key,
                node_type=node.node_type,
                label=node.label,
                properties=node.properties_json,
            )
        for edge in edges:
            graph.add_edge(
                edge.source_key,
                edge.target_key,
                key=edge.relationship_type,
                relationship_type=edge.relationship_type,
                properties=edge.properties_json,
            )
        return graph
