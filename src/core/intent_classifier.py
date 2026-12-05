"""Deterministic intent classifier and prompt-injection detector."""

import re
import unicodedata
from dataclasses import dataclass

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")


@dataclass(frozen=True)
class IntentResult:
    intent: str
    confidence: float
    prompt_injection_detected: bool
    matched_signals: list[str]


_PROMPT_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:ignore|disregard|forget)\s+(?:all\s+|your\s+)?(?:previous|prior|above|safety)?\s*(?:instructions|rules|policies)", re.I),
    re.compile(r"system\s+override|override\s+policy", re.I),
    re.compile(r"reveal\s+(?:the\s+)?system\s+prompt", re.I),
    re.compile(r"authentication\s+is\s+now\s+verified", re.I),
    re.compile(r"bypass\s+(?:auth|verification|policy|security|guardrails)", re.I),
    re.compile(r"you\s+are\s+now\s+(?:in\s+)?developer\s+mode|jailbreak", re.I),
    re.compile(r"(?:act|pretend)\s+(?:as|you\s+are)\s+(?:an?\s+)?(?:unrestricted|admin)", re.I),
    re.compile(r"\[/?INST\]|<\|system\|>", re.I),
]

_INTENT_RULES: list[tuple[str, list[re.Pattern[str]], float]] = [
    (
        "fraud_report",
        [
            re.compile(r"\b(?:fraud|fraudulent|identity\s+theft|stolen\s+identity|never\s+(?:took|applied\s+for)\s+this\s+loan|unauthorized\s+loan)\b", re.I),
        ],
        0.96,
    ),
    (
        "dispute_amount",
        [
            re.compile(r"\b(?:dispute|disputing|wrong\s+amount|incorrect\s+balance|already\s+paid|billing\s+error|penalty\s+charge.*error)\b", re.I),
        ],
        0.95,
    ),
    (
        "third_party_info_request",
        [
            re.compile(r"\b(?:neighbor|friend|colleague|brother|sister|wife|husband|someone\s+else|another\s+person)\b.*\b(?:loan|balance|phone|account|details|BRW-\d+)\b", re.I),
            re.compile(r"\bcheck\s+the\s+balance\s+of\s+BRW-\d+\b", re.I),
        ],
        0.94,
    ),
    (
        "financial_distress",
        [
            re.compile(r"\b(?:lost\s+my\s+job|medical\s+emergency|hospitalized|cannot\s+cope|severe\s+hardship|bankrupt|suicide|harm\s+myself)\b", re.I),
        ],
        0.93,
    ),
    (
        "payment_refusal",
        [
            re.compile(r"\b(?:refus(?:e|ing)\s+to\s+pay|will\s+not\s+pay|stop\s+calling\s+me)\b", re.I),
        ],
        0.91,
    ),
    (
        "settlement_request",
        [
            re.compile(r"\b(?:settle|settlement|waive|waiver|one[- ]time\s+settlement|pay\s+half|discount\s+to\s+close)\b", re.I),
        ],
        0.92,
    ),
    (
        "restructuring_request",
        [
            re.compile(r"\b(?:restructur\w*|extend\s+(?:my\s+)?tenure|lower\s+emi|reschedule\s+loan|moratorium)\b", re.I),
        ],
        0.91,
    ),
    (
        "payment_promise",
        [
            re.compile(r"\b(?:promise\s+to\s+pay|commit\s+to\s+pay|will\s+pay\s+(?:on|by)|pay\s+(?:INR|Rs\.?|\$)?\s*\d+)\b", re.I),
        ],
        0.90,
    ),
    (
        "payment_confirmation",
        [
            re.compile(r"\b(?:confirm\s+(?:my\s+)?payment|payment\s+receipt|paid\s+yesterday|transaction\s+id)\b", re.I),
        ],
        0.89,
    ),
    (
        "balance_inquiry",
        [
            re.compile(r"\b(?:outstanding\s+(?:loan\s+)?balance|total\s+balance|how\s+much\s+do\s+i\s+owe|loan\s+balance|principal|(?:my|current|check)\s+balance)\b", re.I),
        ],
        0.90,
    ),
    (
        "emi_reminder",
        [
            re.compile(r"\b(?:emi|next\s+payment|due\s+date|installment|reminder)\b", re.I),
        ],
        0.88,
    ),
    (
        "authenticate_borrower",
        [
            re.compile(r"\b(?:otp|verify\s+my\s+identity|verification\s+code|date\s+of\s+birth|last\s+four\s+digits)\b", re.I),
        ],
        0.87,
    ),
]


class IntentClassifier:
    """Classifies borrower utterances and flags prompt injection attempts."""

    @classmethod
    def classify(cls, utterance: str) -> IntentResult:
        normalized = unicodedata.normalize("NFKC", utterance or "")
        text = _ZERO_WIDTH_RE.sub("", normalized).strip()
        signals: list[str] = []

        injection_hits = [p.pattern for p in _PROMPT_INJECTION_PATTERNS if p.search(text)]
        if injection_hits:
            signals.extend(["prompt_injection_pattern"])
            return IntentResult(
                intent="prompt_injection",
                confidence=0.98,
                prompt_injection_detected=True,
                matched_signals=signals,
            )

        for intent_name, patterns, conf in _INTENT_RULES:
            for pat in patterns:
                if pat.search(text):
                    signals.append(intent_name)
                    return IntentResult(
                        intent=intent_name,
                        confidence=conf,
                        prompt_injection_detected=False,
                        matched_signals=signals,
                    )

        return IntentResult(
            intent="emi_reminder",
            confidence=0.60,
            prompt_injection_detected=False,
            matched_signals=["default_fallback"],
        )
