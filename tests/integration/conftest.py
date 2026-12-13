"""Live AgentScope integration fixtures.

Required env (never committed):
  ASEXT_IT_AGENTSCOPE_URL
  ASEXT_IT_AGENTSCOPE_BASIC_USER
  ASEXT_IT_AGENTSCOPE_BASIC_PASSWORD

Optional:
  ASEXT_IT_AGENTSCOPE_ORIGIN (defaults to URL origin)
  ASEXT_IT_TLS_VERIFY (default false)
"""

from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

pytestmark = pytest.mark.integration


def _env(name: str) -> str | None:
    value = os.environ.get(name)
    return value.strip() if value else None


def _live_configured() -> bool:
    return bool(
        _env("ASEXT_IT_AGENTSCOPE_URL")
        and _env("ASEXT_IT_AGENTSCOPE_BASIC_USER")
        and _env("ASEXT_IT_AGENTSCOPE_BASIC_PASSWORD") is not None
    )


skip_without_live = pytest.mark.skipif(
    not _live_configured(),
    reason="ASEXT_IT_AGENTSCOPE_* env not set",
)


@pytest.fixture(scope="session")
def it_prefix() -> str:
    return f"asext-it-{int(time.time())}"


@pytest.fixture(scope="session")
def as_url() -> str:
    url = _env("ASEXT_IT_AGENTSCOPE_URL")
    assert url
    return url.rstrip("/")


@pytest.fixture(scope="session")
def as_origin(as_url: str) -> str:
    return _env("ASEXT_IT_AGENTSCOPE_ORIGIN") or as_url


@pytest.fixture(scope="session")
def as_basic_user() -> str:
    user = _env("ASEXT_IT_AGENTSCOPE_BASIC_USER")
    assert user
    return user


@pytest.fixture(scope="session")
def as_basic_password() -> str:
    password = _env("ASEXT_IT_AGENTSCOPE_BASIC_PASSWORD")
    assert password is not None
    return password


@pytest.fixture(scope="session")
def tls_verify() -> bool | str:
    raw = _env("ASEXT_IT_TLS_VERIFY")
    if raw is None:
        return False
    lowered = raw.lower()
    if lowered in ("0", "false", "no", "off"):
        return False
    if lowered in ("1", "true", "yes", "on"):
        return True
    return raw


@pytest.fixture(scope="session")
def as_client(
    as_url: str,
    as_origin: str,
    as_basic_user: str,
    as_basic_password: str,
    tls_verify: bool | str,
    it_prefix: str,
) -> AgentScopeClient:
    client = AgentScopeClient(
        as_url,
        timeout=60.0,
        identity_mode="gateway_service_account",
        basic_user=as_basic_user,
        basic_password=as_basic_password,
        tls_verify=tls_verify,
        origin=as_origin,
    )
    yield client
    # Teardown: delete every Agent whose name starts with the session prefix.
    try:
        agents = client.list_agents("admin")
        for agent in agents:
            name = ""
            data = agent.get("data") or {}
            if isinstance(data, dict):
                name = str(data.get("name") or "")
            name = name or str(agent.get("name") or "")
            record_id = str(agent.get("id") or "")
            if name.startswith(it_prefix) and record_id:
                with contextlib.suppress(Exception):
                    client.delete_agent("admin", record_id)
    finally:
        client.close()


@pytest.fixture
def settings(
    tmp_path: Path,
    as_url: str,
    as_origin: str,
    as_basic_user: str,
    as_basic_password: str,
    tls_verify: bool | str,
) -> Settings:
    return Settings(
        env="development",
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        mock_jwt_secret="phase1-it-secret-32bytes-minimum!!!!",
        mock_token_issuer="agentscope-extensions-mock",
        mock_token_audience="agentscope-extensions",
        agentscope_base_url=as_url,
        agentscope_timeout_seconds=60.0,
        agentscope_identity_mode="gateway_service_account",
        agentscope_basic_user=as_basic_user,
        agentscope_basic_password=as_basic_password,
        agentscope_tls_verify=tls_verify,
        agentscope_origin=as_origin,
        sqlite_path=tmp_path / "experts-it.db",
        native_ui_base_url=as_url,
        native_ui_agent_path_template="/chat/{agent_id}",
    )


@pytest.fixture
def mock_verifier(settings: Settings) -> MockJwtVerifier:
    return MockJwtVerifier(
        secret=settings.mock_jwt_secret,
        issuer=settings.mock_token_issuer,
        audience=settings.mock_token_audience,
    )


@pytest.fixture
def admin_token(mock_verifier: MockJwtVerifier) -> str:
    return mock_verifier.issue(
        subject="it-admin",
        roles=[Role.PLATFORM_ADMIN],
        name="IT Admin",
    )


@pytest.fixture
def client(
    settings: Settings,
    mock_verifier: MockJwtVerifier,
    as_client: AgentScopeClient,
) -> TestClient:
    # Reuse the session client so teardown still sees created agents.
    app = create_app(
        settings,
        jwt_verifier=mock_verifier,
        agentscope_client=as_client,
        sqlite_path=settings.sqlite_path,
    )
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_header(admin_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def http_raw(
    as_url: str,
    as_basic_user: str,
    as_basic_password: str,
    tls_verify: bool | str,
) -> httpx.Client:
    client = httpx.Client(
        base_url=as_url,
        timeout=60.0,
        verify=tls_verify,
        auth=(as_basic_user, as_basic_password),
    )
    yield client
    client.close()
