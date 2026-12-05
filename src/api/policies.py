"""Policy and Knowledge Graph inspection and validation endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.database.models import GraphEdge, GraphNode, Policy
from src.database.session import get_db
from src.policies.loader import policy_registry
from src.schemas.policies import (
    GraphEdgeSchema,
    GraphNodeSchema,
    GraphValidationResponse,
    PolicyGraphResponse,
    PolicySummary,
)
from src.security.auth import require_role

router = APIRouter(prefix="/api/policies", tags=["Policies & Knowledge Graph"])


@router.get("", response_model=list[PolicySummary])
def list_policies(
    version: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    target_ver = version or policy_registry.get_active_version(db)
    rows = db.query(Policy).filter(Policy.policy_version == target_ver).all()
    return [PolicySummary.model_validate(r, from_attributes=True) for r in rows]


@router.get("/graph", response_model=PolicyGraphResponse)
def get_policy_graph(
    version: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    target_ver = version or policy_registry.get_active_version(db)
    # Ensure graph is valid & buildable
    policy_registry.get_graph(db, policy_version=target_ver)
    nodes = db.query(GraphNode).filter(GraphNode.policy_version == target_ver).all()
    edges = db.query(GraphEdge).filter(GraphEdge.policy_version == target_ver).all()
    return PolicyGraphResponse(
        policy_version=target_ver,
        nodes=[
            GraphNodeSchema(
                node_key=n.node_key,
                node_type=n.node_type,
                label=n.label,
                properties=n.properties_json,
            )
            for n in nodes
        ],
        edges=[
            GraphEdgeSchema(
                source_key=e.source_key,
                target_key=e.target_key,
                relationship_type=e.relationship_type,
                properties=e.properties_json,
            )
            for e in edges
        ],
        node_count=len(nodes),
        edge_count=len(edges),
    )


@router.post("/validate", response_model=GraphValidationResponse)
def validate_policy_graph(
    version: Optional[str] = Query(default=None),
    _role: str = Depends(require_role("admin", "auditor")),
    db: Session = Depends(get_db),
):
    report = policy_registry.validate_version(db, policy_version=version)
    db.commit()
    return GraphValidationResponse(
        policy_version=report.policy_version,
        is_valid=report.is_valid,
        errors=report.errors,
        warnings=report.warnings,
        checked_nodes=report.checked_nodes,
        checked_edges=report.checked_edges,
    )
