"""Runtime configuration for the Phase 1 Expert API."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings.

    Identity boundary (Phase 1 correction):
    - Casdoor login / JWT authenticity belong to **AgentScope native identity**.
    - This Extension **consumes** a trusted principal and performs Expert RBAC.
    - ``auth_mode=mock`` is for local/unit tests only.
    - ``auth_mode=forwarded`` accepts identity forwarded by AgentScope (or its
      gateway) under a shared proof secret — not a second Casdoor stack.

    Native debug jump defaults match AgentScope web UI v2.0.13:
    ``/chat/:agentId?/:sessionId?/:memberId?``.
    """

    model_config = SettingsConfigDict(
        env_prefix="ASEXT_",
        env_file=".env",
        extra="ignore",
    )

    auth_mode: Literal["mock", "forwarded"] = "mock"
    # Shared secret proving the forwarder is AgentScope/gateway (not the browser).
    identity_forward_secret: str = "change-me-identity-forward-secret"
    mock_jwt_secret: str = "phase1-dev-mock-secret-change-me-32b"
    # Kept only so mock JWTs have stable iss/aud claims in tests.
    mock_token_issuer: str = "agentscope-extensions-mock"
    mock_token_audience: str = "agentscope-extensions"

    agentscope_base_url: str = "http://127.0.0.1:3000"
    agentscope_timeout_seconds: float = 30.0

    sqlite_path: Path = Field(
        default_factory=lambda: Path(".data") / "experts.db",
    )

    native_ui_base_url: str = "http://127.0.0.1:3000"
    native_ui_agent_path_template: str = "/chat/{agent_id}"

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"],
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
