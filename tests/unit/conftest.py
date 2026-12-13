"""Shared fixtures for Phase 1 unit tests."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import ActorContext, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

_TEST_CHAT_MODEL_CONFIG = json.dumps(
    {
        "type": "openai",
        "credential_id": "cred_test_fake",
        "model": "gpt-test",
        "parameters": {"temperature": 0},
    }
)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        mock_token_issuer="agentscope-extensions-mock",
        mock_token_audience="agentscope-extensions",
        mock_jwt_secret="phase1-test-secret-32bytes-minimum!!",
        identity_forward_secret="forward-secret-for-tests",
        agentscope_base_url="http://agentscope.test",
        sqlite_path=tmp_path / "experts.db",
        native_ui_base_url="http://native.test",
        native_ui_agent_path_template="/chat/{agent_id}",
        cors_origins=["http://localhost:5173"],
        chat_model_config=_TEST_CHAT_MODEL_CONFIG,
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
        subject="user-admin",
        roles=[Role.PLATFORM_ADMIN],
        name="Admin",
        actor_context=ActorContext.ADMIN,
    )


@pytest.fixture
def developer_token(mock_verifier: MockJwtVerifier) -> str:
    return mock_verifier.issue(
        subject="user-dev",
        roles=[Role.EXPERT_DEVELOPER],
        name="Dev",
        actor_context=ActorContext.ADMIN,
    )


@pytest.fixture
def employee_token(mock_verifier: MockJwtVerifier) -> str:
    return mock_verifier.issue(
        subject="user-employee",
        roles=[Role.EMPLOYEE],
        name="Employee",
        actor_context=ActorContext.RUNTIME,
        dept_id="dept-a",
    )


@pytest.fixture
def approver_token(mock_verifier: MockJwtVerifier) -> str:
    return mock_verifier.issue(
        subject="user-approver",
        roles=[Role.DEPARTMENT_ADMIN],
        name="Approver",
        actor_context=ActorContext.ADMIN,
        dept_id="dept-a",
    )


class _AgentScopeMock:
    def __init__(self) -> None:
        self.agents: dict[str, dict] = {}
        self.create_calls: list[dict] = []
        self.delete_calls: list[str] = []
        self.fail_list = False
        self.fail_delete = False
        # Governance source-state knobs (see NativeListResult classification).
        self.list_status: int | None = None
        self.list_total_override: int | None = None
        self.list_payload_invalid = False
        self.share_all = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/agent/schema/v2" and request.method == "GET":
            return httpx.Response(200, json={"schema": {"type": "object"}})
        if path == "/agent/" and request.method == "GET":
            if self.fail_list:
                return httpx.Response(503, text="upstream down")
            if self.list_status is not None:
                return httpx.Response(self.list_status, text="forced")
            if self.list_payload_invalid:
                return httpx.Response(200, json={"agents": "not-a-list"})
            user = request.headers.get("X-User-ID", "")
            agents = [
                a
                for a in self.agents.values()
                if self.share_all or a.get("user_id") == user
            ]
            total = (
                len(agents)
                if self.list_total_override is None
                else self.list_total_override
            )
            return httpx.Response(200, json={"agents": agents, "total": total})
        if path == "/agent/" and request.method == "POST":
            user = request.headers.get("X-User-ID", "")
            body = json.loads(request.content.decode())
            self.create_calls.append({"user_id": user, "body": body})
            agent_id = f"agent_{len(self.agents) + 1}"
            self.agents[agent_id] = {
                "id": agent_id,
                "user_id": user,
                "data": {"id": agent_id, "name": body.get("name")},
            }
            return httpx.Response(201, json={"agent_id": agent_id})
        if path.startswith("/agent/") and request.method == "DELETE":
            agent_id = path.rsplit("/", 1)[-1]
            self.delete_calls.append(agent_id)
            if self.fail_delete:
                return httpx.Response(500, text="delete failed")
            self.agents.pop(agent_id, None)
            return httpx.Response(204)
        return httpx.Response(404, json={"detail": "not found"})


@pytest.fixture
def as_mock() -> _AgentScopeMock:
    return _AgentScopeMock()


@pytest.fixture
def client(
    settings: Settings,
    mock_verifier: MockJwtVerifier,
    as_mock: _AgentScopeMock,
) -> TestClient:
    transport = httpx.MockTransport(as_mock.handler)
    as_client = AgentScopeClient(
        settings.agentscope_base_url,
        transport=transport,
    )
    app = create_app(
        settings,
        jwt_verifier=mock_verifier,
        agentscope_client=as_client,
        sqlite_path=settings.sqlite_path,
    )
    with TestClient(app) as test_client:
        yield test_client
