"""Shared API dependencies (correlation ID, DB session)."""

import uuid

from fastapi import Header


def get_correlation_id(
    x_correlation_id: str | None = Header(default=None, alias="X-Correlation-ID"),
) -> str:
    return x_correlation_id or f"corr_{uuid.uuid4().hex[:14]}"
