"""Runtime configuration for the Phase 1 Expert API."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_FORWARD_SECRET = "change-me-identity-forward-secret"


class ModelConfigMissingError(ValueError):
    """Raised when no ChatModelConfig is available for session create."""

    error_code = "MODEL_CONFIG_MISSING"


def _parse_json_object(raw: str | None, *, field: str) -> dict[str, Any] | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field} must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{field} must be a JSON object")
    return payload


def _parse_json_map(raw: str | None, *, field: str) -> dict[str, dict[str, Any]]:
    payload = _parse_json_object(raw, field=field)
    if payload is None:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for key, value in payload.items():
        if not isinstance(value, dict):
            raise ValueError(f"{field}[{key}] must be a JSON object")
        out[str(key)] = value
    return out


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

    auth_mode: Literal["mock", "forwarded"] = "forwarded"
    # How the admin chain learns the caller's AgentScope native user id.
    # ``forwarded_header`` trusts ``X-AS-Native-User-Id`` only behind a verified
    # identity proof; ``identity_dev_only`` maps subject → native user and is
    # restricted to development + mock auth.
    native_identity_mode: Literal[
        "forwarded_header",
        "identity_dev_only",
    ] = "forwarded_header"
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

    # Native ChatModelConfig JSON (type/credential_id/model/parameters).
    chat_model_config: str | None = None
    fallback_chat_model_config: str | None = None
    # Optional per-expert overrides: {expert_id: ChatModelConfig}.
    expert_chat_model_configs: str | None = None

    storage_backend: Literal["sqlite", "postgresql"] = "sqlite"
    database_url: str | None = None
    redis_url: str | None = None
    # When true, discover/invoke and session continue fail closed if Redis
    # cannot supply the auth epoch. Default false so sqlite unit tests run
    # without a Redis process.
    require_redis_epoch: bool = False
    verify_native_session_owner: bool = False
    hindsight_base_url: str | None = None
    # off: forwarded and mock roles stay authoritative.
    # on: a governance session takes platform_admin / expert_developer from
    # its governance account. Runtime employee calls do not read that table.
    member_gate: Literal["off", "on"] = "off"
    # Used once, only while the gate is on and no platform admin row exists.
    bootstrap_admin_subject: str | None = None
    # Initial credential for that admin. Applied only when the account has
    # none yet, and never written to logs by this process.
    bootstrap_admin_password: str | None = None
    governance_session_ttl_seconds: int = 12 * 60 * 60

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
    # Optional external selectors. Empty means that kind stays unavailable.
    weknora_base_url: str | None = None
    delegation_base_url: str | None = None
    resource_catalog_url: str | None = None
    workbench_catalog_path: Path | None = None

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
    def _storage_backend_requires_url(self) -> Settings:
        url = (self.database_url or "").strip()
        if self.storage_backend == "postgresql" and not url:
            raise ValueError(
                "database_url is required when storage_backend is postgresql"
            )
        return self

    @model_validator(mode="after")
    def _production_guards(self) -> Settings:
        if self.env != "production":
            return self
        if self.auth_mode == "mock":
            raise ValueError(
                "ASEXT_AUTH_MODE=mock is forbidden when ASEXT_ENV=production"
            )
        if self.native_identity_mode == "identity_dev_only":
            raise ValueError(
                "ASEXT_NATIVE_IDENTITY_MODE=identity_dev_only is forbidden "
                "when ASEXT_ENV=production"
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

    def resolve_chat_model_configs(
        self,
        expert_id: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """Resolve primary (+ optional fallback) ChatModelConfig for session create.

        Priority: ``expert_chat_model_configs[expert_id]`` → ``chat_model_config``.
        """
        expert_map = _parse_json_map(
            self.expert_chat_model_configs,
            field="ASEXT_EXPERT_CHAT_MODEL_CONFIGS",
        )
        primary: dict[str, Any] | None = None
        if expert_id and expert_id in expert_map:
            primary = expert_map[expert_id]
        if primary is None:
            primary = _parse_json_object(
                self.chat_model_config,
                field="ASEXT_CHAT_MODEL_CONFIG",
            )
        if primary is None:
            raise ModelConfigMissingError(
                "ASEXT_CHAT_MODEL_CONFIG (or expert override) is required "
                "to create a native AgentScope session"
            )
        fallback = _parse_json_object(
            self.fallback_chat_model_config,
            field="ASEXT_FALLBACK_CHAT_MODEL_CONFIG",
        )
        return primary, fallback


@lru_cache
def get_settings() -> Settings:
    return Settings()
