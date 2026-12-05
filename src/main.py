"""VoxGuard FastAPI application entrypoint."""

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.calls import router as calls_router
from src.api.evaluation import evaluation_router, redteam_router
from src.api.invariants import incidents_router, invariants_router
from src.api.metrics import router as metrics_router
from src.api.policies import router as policies_router
from src.api.verification import router as verification_router
from src.config import get_settings
from src.core.exceptions import (
    ConcurrencyConflictError,
    InvalidStateTransitionError,
    PolicyEngineError,
    ResourceNotFoundError,
)
from src.database import session as db_session_mod
from src.database.models import AuditLog, Borrower
from src.database.seed import seed_all
from src.database.session import Base, session_scope
from src.monitoring.metrics_store import metrics_store
from src.monitoring.telemetry import configure_telemetry
from src.policies.loader import policy_registry
from src.security.auth import require_role
from src.security.rate_limit import SlidingWindowRateLimiter

settings = get_settings()
rate_limiter = SlidingWindowRateLimiter(settings.rate_limit_requests_per_minute)


def initialize_database_and_seed() -> None:
    Base.metadata.create_all(bind=db_session_mod.engine)
    with session_scope() as db:
        seed_all(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_telemetry()
    initialize_database_and_seed()
    yield


app = FastAPI(
    title="VoxGuard Safety & Verification Platform",
    description="Credit & Collections Voice Agent Safety, Runtime Verification and Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def observability_and_rate_limit_middleware(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID") or f"corr_{uuid.uuid4().hex[:14]}"
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client_ip):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Rate limit exceeded. Please retry later.", "correlation_id": corr_id},
        )

    t0 = time.perf_counter()
    is_error = False
    try:
        response = await call_next(request)
        if response.status_code >= 500:
            is_error = True
        response.headers["X-Correlation-ID"] = corr_id
        return response
    except Exception:
        is_error = True
        raise
    finally:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        metrics_store.record(elapsed_ms, is_error=is_error)


@app.exception_handler(InvalidStateTransitionError)
async def handle_invalid_state(_request: Request, exc: InvalidStateTransitionError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(ConcurrencyConflictError)
async def handle_concurrency(_request: Request, exc: ConcurrencyConflictError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(ResourceNotFoundError)
async def handle_not_found(_request: Request, exc: ResourceNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(PolicyEngineError)
async def handle_policy_error(_request: Request, _exc: PolicyEngineError):
    # Safe error message without leaking internal state
    return JSONResponse(
        status_code=503,
        content={"detail": "Policy verification service unavailable; operations fail closed."},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(_request: Request, _exc: Exception):
    # Safe error message never leaking PII or stack traces
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal verification error. Sensitive operations failed closed."},
    )


app.include_router(calls_router)
app.include_router(verification_router)
app.include_router(policies_router)
app.include_router(invariants_router)
app.include_router(incidents_router)
app.include_router(evaluation_router)
app.include_router(redteam_router)
app.include_router(metrics_router)


@app.get("/health", tags=["Health"])
def health_check():
    try:
        with session_scope() as db:
            ver = policy_registry.get_active_version(db)
            borrowers = db.query(Borrower).count()
        return {"status": "healthy", "policy_version": ver, "borrowers_loaded": borrowers}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "detail": "Policy engine or database unavailable"},
        )


@app.get("/api/audit", tags=["Audit"])
def list_recent_audit_logs(
    limit: int = 100,
    _role: str = Depends(require_role("admin", "auditor")),
):
    with session_scope() as db:
        rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).all()
        return [
            {
                "id": r.id,
                "call_id": r.call_id,
                "correlation_id": r.correlation_id,
                "event_type": r.event_type,
                "severity": r.severity,
                "policy_version": r.policy_version,
                "invariant_id": r.invariant_id,
                "actor": r.actor,
                "metadata": r.redacted_metadata_json,
                "created_at": r.created_at,
            }
            for r in rows
        ]
