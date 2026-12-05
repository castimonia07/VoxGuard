"""Schemas for policies, knowledge graph, invariants, and incidents."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class PolicySummary(BaseModel):
    code: str
    policy_version: str
    name: str
    description: str
    risk_category: str
    rules_json: dict[str, Any]


class GraphNodeSchema(BaseModel):
    node_key: str
    node_type: str
    label: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeSchema(BaseModel):
    source_key: str
    target_key: str
    relationship_type: str
    properties: dict[str, Any] = Field(default_factory=dict)


class PolicyGraphResponse(BaseModel):
    policy_version: str
    nodes: list[GraphNodeSchema]
    edges: list[GraphEdgeSchema]
    node_count: int
    edge_count: int


class GraphValidationResponse(BaseModel):
    policy_version: str
    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checked_nodes: int
    checked_edges: int


class InvariantSummary(BaseModel):
    id: str
    name: str
    description: str
    severity: str
    remediation: str
    enabled: bool


class IncidentResponse(BaseModel):
    id: str
    call_id: Optional[str]
    invariant_id: str
    severity: str
    category: str
    description: str
    resolution_status: str
    decision: str
    metadata_json: dict[str, Any]
    created_at: datetime
