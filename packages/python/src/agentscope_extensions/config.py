"""Runtime configuration for the Phase 1 Expert API."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings.

    ``AUTH_MODE=mock`` is the default so unit tests and local Console work
    without a Casdoor tenant. Switch to ``casdoor`` when JWKS is available.
    """

    model_config = SettingsConfigDict(
        env_prefix="ASEXT_",
        env_file=".env",
        extra="ignore",
    )

    auth_mode: Literal["mock", "casdoor"] = "mock"
    casdoor_issuer: str = "https://casdoor.example.com"
    casdoor_audience: str = "agentscope-extensions"
    casdoor_jwks_url: str = "https://casdoor.example.com/.well-known/jwks"
    mock_jwt_secret: str = "phase1-dev-mock-secret-change-me"

    agentscope_base_url: str = "http://127.0.0.1:3000"
    agentscope_timeout_seconds: float = 30.0

    sqlite_path: Path = Field(
        default_factory=lambda: Path(".data") / "experts.db",
    )

    native_ui_base_url: str = "http://127.0.0.1:3000"
    native_ui_agent_path_template: str = "/agents/{agent_id}"

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"],
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
