"""Runtime configuration for the Phase 1 Expert API."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_FORWARD_SECRET = "change-me-identity-forward-secret"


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

    env: Literal["development", "production"] = "development"

    auth_mode: Literal["mock", "forwarded"] = "mock"
    # Shared secret proving the forwarder is AgentScope/gateway (not the browser).
    identity_forward_secret: str = _PLACEHOLDER_FORWARD_SECRET
    mock_jwt_secret: str = "phase1-dev-mock-secret-change-me-32b"
    # Kept only so mock JWTs have stable iss/aud claims in tests.
    mock_token_issuer: str = "agentscope-extensions-mock"
    mock_token_audience: str = "agentscope-extensions"

    agentscope_base_url: str = "http://127.0.0.1:3000"
    agentscope_timeout_seconds: float = 30.0
    agentscope_identity_mode: Literal[
        "forward_subject",
        "gateway_service_account",
    ] = "forward_subject"
    agentscope_basic_user: str | None = None
    agentscope_basic_password: str | None = None
    # true / false / path to CA bundle
    agentscope_tls_verify: bool | str = True
    agentscope_origin: str | None = None

    storage_backend: Literal["sqlite", "postgresql"] = "sqlite"
    database_url: str | None = None
    redis_url: str | None = None

    sqlite_path: Path = Field(
        default_factory=lambda: Path(".data") / "experts.db",
    )

    native_ui_base_url: str = "http://127.0.0.1:3000"
    native_ui_agent_path_template: str = "/chat/{agent_id}"

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"],
    )

    # Public base URL of this Extension API (MCP proxy URLs in assembly).
    extension_base_url: str = "http://127.0.0.1:8080"

    @field_validator("native_ui_agent_path_template")
    @classmethod
    def _validate_path_template(cls, value: str) -> str:
        if "{agent_id}" not in value:
            raise ValueError("native_ui_agent_path_template must contain {agent_id}")
        if not value.startswith("/"):
            raise ValueError(
                "native_ui_agent_path_template must be a relative path starting with /"
            )
        return value

    @field_validator("agentscope_tls_verify", mode="before")
    @classmethod
    def _parse_tls_verify(cls, value: object) -> bool | str:
        if isinstance(value, bool):
            return value
        if value is None:
            return True
        text = str(value).strip()
        lowered = text.lower()
        if lowered in ("1", "true", "yes", "on"):
            return True
        if lowered in ("0", "false", "no", "off"):
            return False
        return text  # CA bundle path

    @model_validator(mode="after")
    def _production_guards(self) -> Settings:
        if self.env != "production":
            return self
        if self.auth_mode == "mock":
            raise ValueError(
                "ASEXT_AUTH_MODE=mock is forbidden when ASEXT_ENV=production"
            )
        if self.identity_forward_secret in (
            "",
            _PLACEHOLDER_FORWARD_SECRET,
        ):
            raise ValueError(
                "ASEXT_IDENTITY_FORWARD_SECRET must be set to a non-placeholder "
                "value when ASEXT_ENV=production"
            )
        if self.agentscope_identity_mode == "gateway_service_account" and (
            not self.agentscope_basic_user or self.agentscope_basic_password is None
        ):
            raise ValueError(
                "ASEXT_AGENTSCOPE_BASIC_USER/PASSWORD required for "
                "gateway_service_account in production"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
