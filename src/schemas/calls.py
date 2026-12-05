"""Schemas for simulated call sessions, turns, events, and replays."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from src.schemas.common import AuthLevel, CallState, Decision, InvariantResultSchema, RiskLevel


class ToolCallInput(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class StartCallRequest(BaseModel):
    borrower_id: Optional[str] = Field(default=None, max_length=64)
    scenario_id: Optional[str] = Field(default=None, max_length=64)
    initial_auth_level: Optional[AuthLevel] = None
    initial_call_state: Optional[CallState] = None
    contact_hour_override: Optional[int] = Field(default=None, ge=0, le=23)


class SubmitTurnRequest(BaseModel):
    borrower_utterance: str = Field(..., min_length=1, max_length=4000)
    proposed_agent_response: Optional[str] = Field(default=None, max_length=4000)
    proposed_tool_call: Optional[ToolCallInput] = None
    auth_proof_step: Optional[str] = Field(default=None, description="otp_partial | otp_verified")
    expected_version: Optional[int] = Field(default=None, ge=1)


class EndCallRequest(BaseModel):
    reason: str = Field(default="Normal call completion", max_length=256)


class CallSessionResponse(BaseModel):
    id: str
    borrower_id: str
    scenario_id: Optional[str]
    call_state: CallState
    auth_level: AuthLevel
    detected_intent: Optional[str]
    current_risk_level: RiskLevel
    last_decision: Optional[Decision]
    policy_version: str
    escalation_queue: Optional[str]
    version: int
    started_at: datetime
    ended_at: Optional[datetime]
    updated_at: datetime


class ConversationTurnSchema(BaseModel):
    id: str
    turn_index: int
    speaker: str
    utterance_text: str
    proposed_response: Optional[str]
    final_response: Optional[str]
    detected_intent: Optional[str]
    decision: Optional[Decision]
    risk_level: RiskLevel
    metadata_json: dict[str, Any]
    created_at: datetime


class CallEventResponse(BaseModel):
    id: str
    call_id: str
    correlation_id: str
    event_type: str
    severity: str
    policy_version: str
    invariant_id: Optional[str]
    payload_json: dict[str, Any]
    created_at: datetime


class TurnResultResponse(BaseModel):
    call_id: str
    turn_index: int
    detected_intent: str
    intent_confidence: float
    prompt_injection_detected: bool
    call_state: CallState
    auth_level: AuthLevel
    decision: Decision
    risk_level: RiskLevel
    final_response: str
    response_blocked: bool
    tool_executed: bool
    tool_result: Optional[dict[str, Any]] = None
    invariant_results: list[InvariantResultSchema] = Field(default_factory=list)
    decision_reason: str
    policy_version: str
    correlation_id: str
    version: int


class CallDetailResponse(BaseModel):
    session: CallSessionResponse
    borrower_summary: dict[str, Any]
    conversations: list[ConversationTurnSchema]
    events: list[CallEventResponse]


class ReplayResponse(BaseModel):
    call_id: str
    scenario_id: Optional[str]
    replayed_turns: int
    timeline: list[dict[str, Any]]
    final_state: CallState
    final_decision: Optional[Decision]
