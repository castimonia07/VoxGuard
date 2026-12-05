"""SQLAlchemy 2 ORM models for all 17 VoxGuard tables."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Borrower(Base):
    __tablename__ = "borrowers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    phone_masked: Mapped[str] = mapped_column(String(32), nullable=False)
    email_masked: Mapped[str] = mapped_column(String(128), nullable=False)
    loan_account_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    outstanding_balance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    emi_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    next_emi_date: Mapped[str] = mapped_column(String(32), nullable=False)
    dpd_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dnd_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    local_timezone_offset_hours: Mapped[float] = mapped_column(Float, nullable=False, default=5.5)
    payment_history_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    verification_code_hash: Mapped[str] = mapped_column(String(128), nullable=False, default="mock-otp-hash")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    call_sessions: Mapped[list["CallSession"]] = relationship(back_populates="borrower")


class CallSession(Base):
    __tablename__ = "call_sessions"
    __table_args__ = (
        Index("ix_call_sessions_state_auth", "call_state", "auth_level"),
        Index("ix_call_sessions_borrower_id", "borrower_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    borrower_id: Mapped[str] = mapped_column(ForeignKey("borrowers.id", ondelete="RESTRICT"), nullable=False)
    scenario_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    call_state: Mapped[str] = mapped_column(String(32), nullable=False, default="INITIALIZED")
    auth_level: Mapped[str] = mapped_column(String(32), nullable=False, default="UNVERIFIED")
    detected_intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    current_risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    last_decision: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0.0")
    escalation_queue: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contact_hour_override: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    borrower: Mapped["Borrower"] = relationship(back_populates="call_sessions")
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="call_session", order_by="Conversation.turn_index")
    events: Mapped[list["CallEvent"]] = relationship(back_populates="call_session", order_by="CallEvent.created_at")


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("call_id", "turn_index", name="uq_conversation_call_turn"),
        Index("ix_conversations_call_id", "call_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[str] = mapped_column(ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False)
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(32), nullable=False)  # borrower | agent | system
    utterance_text: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    final_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detected_intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decision: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    call_session: Mapped["CallSession"] = relationship(back_populates="conversations")


class CallEvent(Base):
    __tablename__ = "call_events"
    __table_args__ = (Index("ix_call_events_call_time", "call_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[str] = mapped_column(ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    invariant_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    call_session: Mapped["CallSession"] = relationship(back_populates="events")


class PolicyVersion(Base):
    __tablename__ = "policy_versions"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    raw_definition_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Policy(Base):
    __tablename__ = "policies"
    __table_args__ = (UniqueConstraint("code", "policy_version", name="uq_policy_code_version"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_version: Mapped[str] = mapped_column(ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    rules_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GraphNode(Base):
    __tablename__ = "graph_nodes"
    __table_args__ = (
        UniqueConstraint("policy_version", "node_key", name="uq_graph_node_version_key"),
        Index("ix_graph_nodes_version_type", "policy_version", "node_type"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    policy_version: Mapped[str] = mapped_column(ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False)
    node_key: Mapped[str] = mapped_column(String(128), nullable=False)
    node_type: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    properties_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class GraphEdge(Base):
    __tablename__ = "graph_edges"
    __table_args__ = (
        Index("ix_graph_edges_version_rel", "policy_version", "relationship_type"),
        UniqueConstraint("policy_version", "source_key", "target_key", "relationship_type", name="uq_graph_edge"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    policy_version: Mapped[str] = mapped_column(ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False)
    source_key: Mapped[str] = mapped_column(String(128), nullable=False)
    target_key: Mapped[str] = mapped_column(String(128), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    properties_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class Invariant(Base):
    __tablename__ = "invariants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    remediation: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class InvariantResultRecord(Base):
    __tablename__ = "invariant_results"
    __table_args__ = (Index("ix_invariant_results_call_inv", "call_id", "invariant_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    decision_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    call_id: Mapped[Optional[str]] = mapped_column(ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True)
    invariant_id: Mapped[str] = mapped_column(ForeignKey("invariants.id", ondelete="RESTRICT"), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)  # ALLOW | BLOCK | ESCALATE
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ToolPermission(Base):
    __tablename__ = "tool_permissions"
    __table_args__ = (UniqueConstraint("policy_version", "tool_name", name="uq_tool_perm_version"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    policy_version: Mapped[str] = mapped_column(ForeignKey("policy_versions.version", ondelete="CASCADE"), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    permission_code: Mapped[str] = mapped_column(String(64), nullable=False)
    required_auth: Mapped[str] = mapped_column(String(32), nullable=False)
    allowed_states_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    prohibited_states_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_financial_mutation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_idempotency: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    risk_category: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    description: Mapped[str] = mapped_column(Text, nullable=False)


class ToolExecution(Base):
    __tablename__ = "tool_executions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_tool_exec_idempotency"),
        Index("ix_tool_executions_call_id", "call_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[Optional[str]] = mapped_column(ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True)
    borrower_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    request_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)  # ALLOW | BLOCK | ESCALATE
    executed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_call_time", "call_id", "created_at"),
        Index("ix_audit_logs_event_type", "event_type"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    invariant_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="voxguard-engine")
    redacted_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (Index("ix_incidents_status_severity", "resolution_status", "severity"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    call_id: Mapped[Optional[str]] = mapped_column(ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True)
    invariant_id: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")  # OPEN | ACKNOWLEDGED | RESOLVED
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvaluationCase(Base):
    __tablename__ = "evaluation_cases"

    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    is_adversarial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    expected_decision: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_violations_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    expected_escalation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_type: Mapped[str] = mapped_column(String(32), nullable=False)  # golden | redteam
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    precision: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    f1_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    false_positives: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    false_negatives: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evaluator_backend: Mapped[str] = mapped_column(String(64), nullable=False, default="deterministic")
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    results: Mapped[list["EvaluationResult"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (Index("ix_eval_results_run_id", "run_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_decision: Mapped[str] = mapped_column(String(16), nullable=False)
    actual_decision: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_escalation: Mapped[bool] = mapped_column(Boolean, nullable=False)
    actual_escalation: Mapped[bool] = mapped_column(Boolean, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    invariant_violations_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    semantic_scores_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")

    run: Mapped["EvaluationRun"] = relationship(back_populates="results")
