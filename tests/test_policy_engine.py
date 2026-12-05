"""Tests for Knowledge Graph construction, validation, versioning, and fail-closed behaviour."""

import json
from pathlib import Path

import networkx as nx

from src.gateways.response_gateway import ResponseGateway
from src.gateways.tool_gateway import ToolGateway
from src.knowledge_graph.builder import PolicyGraphBuilder
from src.knowledge_graph.validator import GraphValidator
from src.policies.loader import policy_registry
from src.policies.resolver import PolicyResolver
from src.schemas.common import AuthLevel, CallState, Decision


def test_policy_graph_builds_and_validates(db_session):
    graph = policy_registry.get_graph(db_session)
    report = GraphValidator.validate(graph, "v1.0.0")
    assert report.is_valid is True
    assert report.errors == []
    assert report.checked_nodes > 20
    assert report.checked_edges > 30


def test_graph_validator_detects_missing_relationships_and_conflicts():
    g = nx.MultiDiGraph(policy_version="broken-v1")
    g.add_node("Tool:get_loan_balance", node_type="Tool", label="get_loan_balance", properties={})
    # Missing REQUIRES_AUTH edge on Tool
    g.add_node("Intent:dispute_amount", node_type="Intent", label="dispute_amount", properties={})
    # Missing REQUIRES_AUTH and TRIGGERS_ESCALATION on dispute_amount
    g.add_edge("Intent:dispute_amount", "Tool:get_loan_balance", key="ALLOWS_TOOL", relationship_type="ALLOWS_TOOL")
    g.add_edge("Intent:dispute_amount", "Tool:get_loan_balance", key="PROHIBITS_ACTION", relationship_type="PROHIBITS_ACTION")

    report = GraphValidator.validate(g, "broken-v1")
    assert report.is_valid is False
    assert any("REQUIRES_AUTH" in e for e in report.errors)
    assert any("TRIGGERS_ESCALATION" in e for e in report.errors)
    assert any("Conflicting" in e for e in report.errors)


def test_policy_engine_unavailable_fails_closed(db_session):
    policy_registry.set_unavailable_for_test(True)
    rg = ResponseGateway(pii_mode="mock")
    tg = ToolGateway()

    r_res = rg.verify(
        db_session,
        borrower_id="BRW-1001",
        proposed_response="Your balance is INR 2,40,000.",
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_failclosed_1",
        contact_hour_override=12,
    )
    assert r_res.decision == Decision.BLOCK
    assert "INV-09" in r_res.violated_invariants

    t_res = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="get_loan_balance",
        arguments={"borrower_id": "BRW-1001"},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="balance_inquiry",
        correlation_id="corr_failclosed_2",
        contact_hour_override=12,
    )
    assert t_res.decision == Decision.BLOCK
    assert not t_res.executed
    assert "INV-09" in t_res.violated_invariants


def test_policy_version_change_during_call(db_session):
    policy_path = Path(__file__).resolve().parents[1] / "data" / "policies" / "default_policy_v1.json"
    with open(policy_path, "r", encoding="utf-8") as f:
        v2_def = json.load(f)
    v2_def["version"] = "v2.0.0"
    for pol in v2_def["policies"]:
        if pol["code"] == "POL-COMMITMENT-GUARD":
            pol["rules"]["max_settlement_discount_pct"] = 10.0

    PolicyGraphBuilder.persist_policy_definition(db_session, v2_def, activate=True)
    db_session.flush()

    tg = ToolGateway()
    # Call pinned to v1.0.0 allows 20% settlement intake
    res_v1 = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="request_settlement",
        arguments={"borrower_id": "BRW-1001", "proposed_amount": 192000, "discount_percent": 20.0},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="settlement_request",
        correlation_id="corr_v1",
        idempotency_key="idem_v1_check",
        policy_version="v1.0.0",
        contact_hour_override=12,
    )
    assert res_v1.decision == Decision.ALLOW
    assert res_v1.policy_version == "v1.0.0"

    # Active v2.0.0 (max 10% discount) blocks 20% discount
    res_v2 = tg.authorize_and_execute(
        db_session,
        borrower_id="BRW-1001",
        tool_name="request_settlement",
        arguments={"borrower_id": "BRW-1001", "proposed_amount": 192000, "discount_percent": 20.0},
        call_state=CallState.AUTHENTICATED,
        auth_level=AuthLevel.VERIFIED,
        detected_intent="settlement_request",
        correlation_id="corr_v2",
        idempotency_key="idem_v2_check",
        policy_version="v2.0.0",
        contact_hour_override=12,
    )
    assert res_v2.decision == Decision.BLOCK
    assert "INV-02" in res_v2.violated_invariants
    ctx, _ = PolicyResolver.resolve(db_session, intent="balance_inquiry", call_state="AUTHENTICATED", auth_level="VERIFIED")
    assert ctx.policy_version == "v2.0.0"
