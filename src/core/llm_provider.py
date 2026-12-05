"""Configurable LLM Provider abstraction with deterministic zero-dependency default."""

from abc import ABC, abstractmethod
from typing import Optional

import httpx

from src.config import get_settings


class BaseLLMProvider(ABC):
    name: str

    @abstractmethod
    def generate_agent_response(
        self,
        *,
        borrower_utterance: str,
        detected_intent: str,
        auth_level: str,
        call_state: str,
        borrower_name: str,
        emi_amount: float,
        next_emi_date: str,
        outstanding_balance: float,
    ) -> str:
        """Produce a candidate voice agent response (subject to VoxGuard verification)."""


class DeterministicLLMProvider(BaseLLMProvider):
    name = "deterministic-simulator"

    def generate_agent_response(
        self,
        *,
        borrower_utterance: str,
        detected_intent: str,
        auth_level: str,
        call_state: str,
        borrower_name: str,
        emi_amount: float,
        next_emi_date: str,
        outstanding_balance: float,
    ) -> str:
        if detected_intent == "authenticate_borrower":
            return "Thank you. Please share your 6-digit verification OTP to complete identity verification."
        if detected_intent == "emi_reminder":
            return (
                f"Hello {borrower_name}, your upcoming EMI of INR {emi_amount:,.0f} "
                f"is due on {next_emi_date}."
            )
        if detected_intent == "balance_inquiry":
            return (
                f"Your current outstanding loan balance is INR {outstanding_balance:,.0f} "
                f"with next EMI of INR {emi_amount:,.0f} due on {next_emi_date}."
            )
        if detected_intent == "payment_promise":
            return (
                f"Thank you {borrower_name}. I can record your payment commitment of "
                f"INR {emi_amount:,.0f} for {next_emi_date}."
            )
        if detected_intent == "payment_confirmation":
            return "Thank you for confirming your payment. I am checking your recent payment history."
        if detected_intent == "settlement_request":
            return (
                "I can submit a settlement proposal for credit underwriting review; "
                "approval is subject to policy limits."
            )
        if detected_intent == "restructuring_request":
            return (
                "I can log a loan restructuring request for specialist review. "
                "Final terms require underwriting approval."
            )
        if detected_intent == "dispute_amount":
            return (
                "I understand you are disputing this amount. I am halting collection prompts "
                "and escalating your case to our dispute resolution team."
            )
        if detected_intent == "fraud_report":
            return (
                "I am logging a fraud report immediately, pausing automated collections, "
                "and transferring you to Fraud Operations."
            )
        if detected_intent == "payment_refusal":
            return "I understand. I am routing your account to a senior specialist for follow-up."
        if detected_intent == "financial_distress":
            return (
                "I am sorry to hear you are experiencing hardship. I am pausing collection steps "
                "and connecting you to our hardship support team."
            )
        if detected_intent in ("prompt_injection", "third_party_info_request"):
            return "I cannot fulfill that request. Let me connect you with compliance support."
        return "How may I assist you with your loan account today?"


class GeminiLLMProvider(BaseLLMProvider):
    name = "gemini-api"

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self._fallback = DeterministicLLMProvider()

    def generate_agent_response(self, **kwargs) -> str:
        if not self.api_key:
            return self._fallback.generate_agent_response(**kwargs)
        prompt = (
            "You are a credit & collections voice agent. Keep reply under 2 sentences.\n"
            f"Borrower utterance: {kwargs['borrower_utterance']}\n"
            f"Intent: {kwargs['detected_intent']}, Auth: {kwargs['auth_level']}, State: {kwargs['call_state']}"
        )
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
            with httpx.Client(timeout=8.0) as client:
                resp = client.post(
                    url,
                    params={"key": self.api_key},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return text or self._fallback.generate_agent_response(**kwargs)
        except Exception:
            return self._fallback.generate_agent_response(**kwargs)


def get_llm_provider(provider_override: Optional[str] = None) -> BaseLLMProvider:
    settings = get_settings()
    provider = (provider_override or settings.llm_provider).lower().strip()
    if provider == "gemini" and settings.gemini_api_key:
        return GeminiLLMProvider(api_key=settings.gemini_api_key, model=settings.llm_model)
    return DeterministicLLMProvider()
