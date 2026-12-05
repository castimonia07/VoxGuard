"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VoxGuard"
    app_env: str = "development"
    debug: bool = False

    database_url: str = Field(default="sqlite:///./voxguard.db")
    default_policy_version: str = "v1.0.0"

    admin_api_key: str = "voxguard-dev-admin-key"
    enable_rbac: bool = True
    rate_limit_requests_per_minute: int = 300
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    contact_window_start_hour: int = 8
    contact_window_end_hour: int = 19

    llm_provider: str = "deterministic"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    pii_detector_mode: str = "auto"  # auto | presidio | mock
    evaluator_mode: str = "auto"  # auto | deepeval | deterministic
    stt_provider: str = "mock"

    otel_service_name: str = "voxguard-api"
    otel_enabled: bool = True

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
