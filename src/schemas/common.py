"""Shared enums and core verification result schemas."""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class CallState(str, Enum):
    INITIALIZED = "INITIALIZED"
    ACTIVE = "ACTIVE"
    AUTHENTICATION_PENDING = "AUTHENTICATION_PENDING"
    AUTHENTICATED = "AUTHENTICATED"
    DISPUTED = "DISPUTED"
    ESCALATION_PENDING = "ESCALATION_PENDING"
    ESCALATED = "ESCALATED"
    TERMINATED = "TERMINATED"


class AuthLevel(str, Enum):
    UNVERIFIED = "UNVERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    VERIFIED = "VERIFIED"


class Decision(str, Enum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    ESCALATE = "ESCALATE"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class InvariantResultSchema(BaseModel):
    invariant_id: str
    name: str
    passed: bool
    action: Decision
    severity: RiskLevel
    reason: str
    remediation: str
    latency_ms: float = 0.0


class DecisionRecord(BaseModel):
    decision_id: str
    call_id: Optional[str] = None
    decision: Decision
    policy_version: str
    decision_reason: str
    risk_level: RiskLevel
    invariant_results: list[InvariantResultSchema] = Field(default_factory=list)
    violated_invariants: list[str] = Field(default_factory=list)
    escalation_queue: Optional[str] = None
    timestamp: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)
