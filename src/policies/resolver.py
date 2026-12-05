"""Policy resolution combining Knowledge Graph traversal with persistent rules."""

from typing import Any, Optional

from sqlalchemy.orm import Session

from src.knowledge_graph.traversal import PolicyGraphTraversal, ResolvedPolicyContext
from src.policies.loader import policy_registry


class PolicyResolver:
    """Resolves effective policy, auth, tool, and escalation constraints for a session."""

    @staticmethod
    def resolve(
        db: Session,
        *,
        intent: str,
        call_state: str,
        auth_level: str,
        policy_version: Optional[str] = None,
    ) -> tuple[ResolvedPolicyContext, dict[str, Any]]:
        graph = policy_registry.get_graph(db, policy_version=policy_version)
        version = graph.graph["policy_version"]
        context = PolicyGraphTraversal.resolve_for_context(
            graph=graph,
            intent=intent,
            call_state=call_state,
            auth_level=auth_level,
        )
        raw_rules = policy_registry.get_policy_rules(db, policy_version=version)
        return context, raw_rules

    @staticmethod
    def get_tool_spec(
        db: Session,
        tool_name: str,
        policy_version: Optional[str] = None,
    ) -> dict[str, Any] | None:
        graph = policy_registry.get_graph(db, policy_version=policy_version)
        return PolicyGraphTraversal.get_tool_requirements(graph, tool_name)
