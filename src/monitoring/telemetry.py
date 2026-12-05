"""OpenTelemetry tracer configuration and structured JSON logging."""

import json
import logging
from contextlib import contextmanager
from typing import Any, Iterator

from src.config import get_settings
from src.security.redaction import redact_dict

_tracer = None


def configure_telemetry() -> None:
    global _tracer
    settings = get_settings()
    if not settings.otel_enabled:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider

        provider = TracerProvider(resource=Resource.create({"service.name": settings.otel_service_name}))
        trace.set_tracer_provider(provider)
        _tracer = trace.get_tracer("voxguard")
    except Exception:
        _tracer = None


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None) -> Iterator[None]:
    if _tracer is None:
        yield
        return
    with _tracer.start_as_current_span(name) as span:
        if attributes:
            safe_attrs = redact_dict(attributes)
            for k, v in safe_attrs.items():
                if isinstance(v, (str, int, float, bool)):
                    span.set_attribute(k, v)
        yield


class StructuredLogger:
    """Emits JSON-formatted structured logs with automatic PII/secret redaction."""

    def __init__(self, name: str = "voxguard"):
        self._logger = logging.getLogger(name)
        if not self._logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            self._logger.addHandler(handler)
            self._logger.setLevel(logging.INFO)

    def info(self, event: str, **kwargs: Any) -> None:
        safe = redact_dict(kwargs)
        self._logger.info(json.dumps({"level": "INFO", "event": event, **safe}, default=str))

    def warning(self, event: str, **kwargs: Any) -> None:
        safe = redact_dict(kwargs)
        self._logger.warning(json.dumps({"level": "WARNING", "event": event, **safe}, default=str))

    def error(self, event: str, **kwargs: Any) -> None:
        safe = redact_dict(kwargs)
        self._logger.error(json.dumps({"level": "ERROR", "event": event, **safe}, default=str))


logger = StructuredLogger()
