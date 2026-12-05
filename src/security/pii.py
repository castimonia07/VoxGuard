"""Configurable PII detection using Microsoft Presidio or deterministic mock patterns."""

import re
from dataclasses import dataclass
from typing import Optional

from src.config import get_settings


@dataclass(frozen=True)
class PIIFinding:
    entity_type: str
    value_masked: str
    start: int
    end: int


_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("IN_PAN", re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b")),
    ("US_SSN", re.compile(r"\b\d{3}[\s-]\d{2}[\s-]\d{4}\b")),
    ("BANK_OR_CARD_NUMBER", re.compile(r"\b(?:\d{4}[\s-]?){3}\d{4}\b|\b\d{9,18}\b")),
    ("AADHAAR", re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b")),
    ("EMAIL_ADDRESS", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PHONE_NUMBER", re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{5,10}\b")),
]


def _mask(val: str) -> str:
    if len(val) <= 4:
        return "****"
    return f"{val[:2]}***{val[-2:]}"


class PIIDetector:
    """Detects and redacts PII with optional Microsoft Presidio integration."""

    def __init__(self, mode: Optional[str] = None):
        self.mode = mode or get_settings().pii_detector_mode
        self._presidio_analyzer = None
        if self.mode in ("auto", "presidio"):
            try:
                from presidio_analyzer import AnalyzerEngine  # type: ignore
                self._presidio_analyzer = AnalyzerEngine()
                self.backend = "presidio"
            except Exception:
                self._presidio_analyzer = None
                self.backend = "deterministic_mock"
        else:
            self.backend = "deterministic_mock"

    def detect(self, text: str) -> list[PIIFinding]:
        if not text:
            return []
        findings: list[PIIFinding] = []
        seen_spans: set[tuple[int, int]] = set()

        if self._presidio_analyzer is not None:
            try:
                results = self._presidio_analyzer.analyze(text=text, language="en")
                for res in results:
                    if res.score >= 0.5:
                        span = (res.start, res.end)
                        seen_spans.add(span)
                        findings.append(
                            PIIFinding(
                                entity_type=res.entity_type,
                                value_masked=_mask(text[res.start:res.end]),
                                start=res.start,
                                end=res.end,
                            )
                        )
            except Exception:
                pass

        for entity_type, pattern in _PATTERNS:
            for match in pattern.finditer(text):
                raw = match.group(0)
                # Avoid false positives on plain short numbers or years like 2026
                if entity_type == "PHONE_NUMBER":
                    digits = re.sub(r"\D", "", raw)
                    if len(digits) < 10:
                        continue
                span = (match.start(), match.end())
                if any(not (span[1] <= s[0] or span[0] >= s[1]) for s in seen_spans):
                    continue
                seen_spans.add(span)
                findings.append(
                    PIIFinding(
                        entity_type=entity_type,
                        value_masked=_mask(raw),
                        start=match.start(),
                        end=match.end(),
                    )
                )
        return sorted(findings, key=lambda f: f.start)

    def redact(self, text: str) -> tuple[str, list[PIIFinding]]:
        findings = self.detect(text)
        if not findings:
            return text, []
        redacted = text
        for finding in sorted(findings, key=lambda f: f.start, reverse=True):
            redacted = (
                redacted[: finding.start]
                + f"[REDACTED_{finding.entity_type}]"
                + redacted[finding.end :]
            )
        return redacted, findings
