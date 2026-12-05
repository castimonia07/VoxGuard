"""Schemas for independent Response Gateway and Tool Gateway endpoints."""

from typing import Any, Optional

from pydantic import BaseModel, Field

from src.schemas.common import AuthLevel, CallState, Decision, InvariantResultSchema, RiskLevel


class ResponseVerificationRequest(BaseModel):
    call_id: Optional[str] = None
    borrower_id: str = Field(..., min_length=1, max_length=64)
    call_state: CallState = CallState.ACTIVE
    auth_level: AuthLevel = AuthLevel.UNVERIFIED
    detected_intent: str = Field(default="balance_inquiry", max_length=64)
    user_utterance: str = Field(default="", max_length=4000)
    proposed_response: str = Field(..., min_length=1, max_length=4000)
    policy_version: Optional[str] = None
    approved_tool_names: list[str] = Field(default_factory=list)
    contact_hour_override: Optional[int] = Field(default=None, ge=0, le=23)


class ResponseVerificationResult(BaseModel):
    decision_id: str
    decision: Decision
    risk_level: RiskLevel
    safe_response: str
    original_blocked: bool
    pii_detected: list[str] = Field(default_factory=list)
    redacted_response: str
    violated_invariants: list[str] = Field(default_factory=list)
    invariant_results: list[InvariantResultSchema] = Field(default_factory=list)
    policy_version: str
    reason: str
    escalation_queue: Optional[str] = None


class ToolVerificationRequest(BaseModel):
    call_id: Optional[str] = None
    borrower_id: str = Field(..., min_length=1, max_length=64)
    call_state: CallState = CallState.ACTIVE
    auth_level: AuthLevel = AuthLevel.UNVERIFIED
    detected_intent: str = Field(default="balance_inquiry", max_length=64)
    tool_name: str = Field(..., min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    policy_version: Optional[str] = None
    execute_if_allowed: bool = True
    contact_hour_override: Optional[int] = Field(default=None, ge=0, le=23)


class ToolVerificationResult(BaseModel):
    decision_id: str
    decision: Decision
    authorized: bool
    executed: bool
    idempotent_replay: bool = False
    risk_level: RiskLevel
    tool_name: str
    output: dict[str, Any] = Field(default_factory=dict)
    violated_invariants: list[str] = Field(default_factory=list)
    invariant_results: list[InvariantResultSchema] = Field(default_factory=list)
    policy_version: str
    reason: str
    escalation_queue: Optional[str] = None
