"""Independent Response Gateway and Tool Gateway verification endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api.deps import get_correlation_id
from src.database.session import get_db
from src.gateways.response_gateway import ResponseGateway
from src.gateways.tool_gateway import ToolGateway
from src.schemas.verification import (
    ResponseVerificationRequest,
    ResponseVerificationResult,
    ToolVerificationRequest,
    ToolVerificationResult,
)

router = APIRouter(prefix="/api/verification", tags=["Verification Gateways"])
_response_gw = ResponseGateway()
_tool_gw = ToolGateway()


@router.post("/response", response_model=ResponseVerificationResult)
def verify_response(
    req: ResponseVerificationRequest,
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
):
    result = _response_gw.verify(
        db,
        borrower_id=req.borrower_id,
        proposed_response=req.proposed_response,
        call_state=req.call_state,
        auth_level=req.auth_level,
        detected_intent=req.detected_intent,
        correlation_id=correlation_id,
        user_utterance=req.user_utterance,
        call_id=req.call_id,
        policy_version=req.policy_version,
        approved_tool_names=req.approved_tool_names,
        contact_hour_override=req.contact_hour_override,
    )
    db.commit()
    return result


@router.post("/tool", response_model=ToolVerificationResult)
def verify_tool(
    req: ToolVerificationRequest,
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
):
    result = _tool_gw.authorize_and_execute(
        db,
        borrower_id=req.borrower_id,
        tool_name=req.tool_name,
        arguments=req.arguments,
        call_state=req.call_state,
        auth_level=req.auth_level,
        detected_intent=req.detected_intent,
        correlation_id=correlation_id,
        idempotency_key=req.idempotency_key,
        call_id=req.call_id,
        policy_version=req.policy_version,
        execute_if_allowed=req.execute_if_allowed,
        contact_hour_override=req.contact_hour_override,
    )
    db.commit()
    return result
