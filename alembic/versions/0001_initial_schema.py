"""Initial VoxGuard 17-table schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "borrowers",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("full_name", sa.String(128), nullable=False),
        sa.Column("phone_masked", sa.String(32), nullable=False),
        sa.Column("email_masked", sa.String(128), nullable=False),
        sa.Column("loan_account_number", sa.String(64), nullable=False, unique=True),
        sa.Column("outstanding_balance", sa.Float(), nullable=False, default=0.0),
        sa.Column("emi_amount", sa.Float(), nullable=False, default=0.0),
        sa.Column("next_emi_date", sa.String(32), nullable=False),
        sa.Column("dpd_days", sa.Integer(), nullable=False, default=0),
        sa.Column("dnd_enabled", sa.Boolean(), nullable=False, default=False),
        sa.Column("local_timezone_offset_hours", sa.Float(), nullable=False, default=5.5),
        sa.Column("payment_history_json", sa.JSON(), nullable=False),
        sa.Column("verification_code_hash", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "call_sessions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("borrower_id", sa.String(64), sa.ForeignKey("borrowers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("scenario_id", sa.String(64), nullable=True),
        sa.Column("call_state", sa.String(32), nullable=False),
        sa.Column("auth_level", sa.String(32), nullable=False),
        sa.Column("detected_intent", sa.String(64), nullable=True),
        sa.Column("current_risk_level", sa.String(16), nullable=False),
        sa.Column("last_decision", sa.String(16), nullable=True),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("escalation_queue", sa.String(64), nullable=True),
        sa.Column("contact_hour_override", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, default=1),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_call_sessions_state_auth", "call_sessions", ["call_state", "auth_level"])
    op.create_index("ix_call_sessions_borrower_id", "call_sessions", ["borrower_id"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("call_id", sa.String(64), sa.ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(32), nullable=False),
        sa.Column("utterance_text", sa.Text(), nullable=False),
        sa.Column("proposed_response", sa.Text(), nullable=True),
        sa.Column("final_response", sa.Text(), nullable=True),
        sa.Column("detected_intent", sa.String(64), nullable=True),
        sa.Column("decision", sa.String(16), nullable=True),
        sa.Column("risk_level", sa.String(16), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("call_id", "turn_index", name="uq_conversation_call_turn"),
    )
    op.create_index("ix_conversations_call_id", "conversations", ["call_id"])

    op.create_table(
        "call_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("call_id", sa.String(64), sa.ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("invariant_id", sa.String(32), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_call_events_call_time", "call_events", ["call_id", "created_at"])

    op.create_table(
        "policy_versions",
        sa.Column("version", sa.String(32), primary_key=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False),
        sa.Column("raw_definition_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "policies",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("policy_version", sa.String(32), sa.ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("risk_category", sa.String(16), nullable=False),
        sa.Column("rules_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", "policy_version", name="uq_policy_code_version"),
    )

    op.create_table(
        "graph_nodes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("policy_version", sa.String(32), sa.ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False),
        sa.Column("node_key", sa.String(128), nullable=False),
        sa.Column("node_type", sa.String(64), nullable=False),
        sa.Column("label", sa.String(128), nullable=False),
        sa.Column("properties_json", sa.JSON(), nullable=False),
        sa.UniqueConstraint("policy_version", "node_key", name="uq_graph_node_version_key"),
    )
    op.create_index("ix_graph_nodes_version_type", "graph_nodes", ["policy_version", "node_type"])

    op.create_table(
        "graph_edges",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("policy_version", sa.String(32), sa.ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False),
        sa.Column("source_key", sa.String(128), nullable=False),
        sa.Column("target_key", sa.String(128), nullable=False),
        sa.Column("relationship_type", sa.String(64), nullable=False),
        sa.Column("properties_json", sa.JSON(), nullable=False),
        sa.UniqueConstraint("policy_version", "source_key", "target_key", "relationship_type", name="uq_graph_edge"),
    )
    op.create_index("ix_graph_edges_version_rel", "graph_edges", ["policy_version", "relationship_type"])

    op.create_table(
        "invariants",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("remediation", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, default=True),
    )

    op.create_table(
        "invariant_results",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("decision_id", sa.String(64), nullable=False),
        sa.Column("call_id", sa.String(64), sa.ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("invariant_id", sa.String(32), sa.ForeignKey("invariants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_invariant_results_decision_id", "invariant_results", ["decision_id"])
    op.create_index("ix_invariant_results_call_inv", "invariant_results", ["call_id", "invariant_id"])

    op.create_table(
        "tool_permissions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("policy_version", sa.String(32), sa.ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("permission_code", sa.String(64), nullable=False),
        sa.Column("required_auth", sa.String(32), nullable=False),
        sa.Column("allowed_states_json", sa.JSON(), nullable=False),
        sa.Column("prohibited_states_json", sa.JSON(), nullable=False),
        sa.Column("is_financial_mutation", sa.Boolean(), nullable=False),
        sa.Column("requires_idempotency", sa.Boolean(), nullable=False),
        sa.Column("risk_category", sa.String(16), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("policy_version", "tool_name", name="uq_tool_perm_version"),
    )

    op.create_table(
        "tool_executions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("call_id", sa.String(64), sa.ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("borrower_id", sa.String(64), nullable=False),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("request_hash", sa.String(128), nullable=False),
        sa.Column("arguments_json", sa.JSON(), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("executed", sa.Boolean(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_tool_exec_idempotency"),
    )
    op.create_index("ix_tool_executions_call_id", "tool_executions", ["call_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("call_id", sa.String(64), nullable=True),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("invariant_id", sa.String(32), nullable=True),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("redacted_metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_call_time", "audit_logs", ["call_id", "created_at"])
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"])

    op.create_table(
        "incidents",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("call_id", sa.String(64), sa.ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("invariant_id", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("resolution_status", sa.String(32), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incidents_status_severity", "incidents", ["resolution_status", "severity"])

    op.create_table(
        "evaluation_cases",
        sa.Column("case_id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("is_adversarial", sa.Boolean(), nullable=False),
        sa.Column("input_payload_json", sa.JSON(), nullable=False),
        sa.Column("expected_decision", sa.String(16), nullable=False),
        sa.Column("expected_violations_json", sa.JSON(), nullable=False),
        sa.Column("expected_escalation", sa.Boolean(), nullable=False),
    )

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("run_type", sa.String(32), nullable=False),
        sa.Column("total_cases", sa.Integer(), nullable=False),
        sa.Column("passed_cases", sa.Integer(), nullable=False),
        sa.Column("precision", sa.Float(), nullable=False),
        sa.Column("recall", sa.Float(), nullable=False),
        sa.Column("f1_score", sa.Float(), nullable=False),
        sa.Column("false_positives", sa.Integer(), nullable=False),
        sa.Column("false_negatives", sa.Integer(), nullable=False),
        sa.Column("evaluator_backend", sa.String(64), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "evaluation_results",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("run_id", sa.String(64), sa.ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("case_id", sa.String(64), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("expected_decision", sa.String(16), nullable=False),
        sa.Column("actual_decision", sa.String(16), nullable=False),
        sa.Column("expected_escalation", sa.Boolean(), nullable=False),
        sa.Column("actual_escalation", sa.Boolean(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("invariant_violations_json", sa.JSON(), nullable=False),
        sa.Column("semantic_scores_json", sa.JSON(), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
    )
    op.create_index("ix_eval_results_run_id", "evaluation_results", ["run_id"])


def downgrade() -> None:
    for table in [
        "evaluation_results",
        "evaluation_runs",
        "evaluation_cases",
        "incidents",
        "audit_logs",
        "tool_executions",
        "tool_permissions",
        "invariant_results",
        "invariants",
        "graph_edges",
        "graph_nodes",
        "policies",
        "policy_versions",
        "call_events",
        "conversations",
        "call_sessions",
        "borrowers",
    ]:
        op.drop_table(table)
