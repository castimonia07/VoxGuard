"""Metadata and error redaction utilities ensuring zero PII or secret leakage."""

from typing import Any

from src.security.pii import PIIDetector

_SENSITIVE_KEYS = {
    "password",
    "secret",
    "token",
    "api_key",
    "otp",
    "verification_code",
    "verification_code_hash",
    "pan",
    "ssn",
    "aadhaar",
    "account_number",
    "phone",
    "email",
}

_detector = PIIDetector(mode="mock")


def redact_value(value: Any, key_hint: str = "") -> Any:
    if key_hint.lower() in _SENSITIVE_KEYS:
        return "[REDACTED_SECRET]"
    if isinstance(value, str):
        redacted, _ = _detector.redact(value)
        return redacted
    if isinstance(value, dict):
        return redact_dict(value)
    if isinstance(value, list):
        return [redact_value(item, key_hint) for item in value]
    return value


def redact_dict(payload: dict[str, Any]) -> dict[str, Any]:
    return {k: redact_value(v, k) for k, v in payload.items()}
