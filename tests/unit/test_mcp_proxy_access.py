"""MCP proxy access grants."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.api.app import create_app
from agentscope_extensions.config import Settings
from agentscope_extensions.resources.models import ResourceItemBody, ResourceKind
from agentscope_extensions.resources.store import ResourceStore

pytestmark = pytest.mark.unit


@pytest.fixture
def resource_app(tmp_path: Path) -> TestClient:
    settings = Settings(
        auth_mode="mock",
        mock_jwt_secret="mcp-proxy-test-secret-32bytes!!!",
        sqlite_path=tmp_path / "mcp.db",
        agentscope_base_url="http://agentscope.test",
    )
    app = create_app(settings)
    return TestClient(app)


def _seed_assembly(client: TestClient, *, with_grant: bool) -> tuple[str, str]:
    store: ResourceStore = client.app.state.resource_store
    assembly = store.create_assembly_preparing(
        session_id="sess_x",
        workspace_id="ws",
        expert_id="exp_x",
        agent_id="agent_x",
        employee_id="user-employee",
        plan_id="",
        revision=1,
        plan_digest="d",
        assembly_token="tok123",
    )
    aid = assembly["assembly_id"]
    if with_grant:
        store.replace_grants(
            aid,
            [("tool.search", "tool:invoke", "user-employee")],
        )
    # attach fake plan with MCP item
    from agentscope_extensions.resources.models import new_plan_id

    plan_id = new_plan_id()
    store._guard.conn.execute(
        "INSERT INTO resource_plan("
        "plan_id, expert_id, revision, status, plan_digest, owner_id, "
        "created_at, updated_at, updated_by, runtime_profile_id"
        ") VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            plan_id,
            "exp_x",
            1,
            "ACTIVE",
            "d",
            "admin",
            "now",
            "now",
            "admin",
            None,
        ),
    )
    store._guard.conn.execute(
        "UPDATE session_assembly SET plan_id=? WHERE assembly_id=?",
        (plan_id, aid),
    )
    store._guard.conn.commit()
    item = ResourceItemBody(
        kind=ResourceKind.MCP,
        resource_ref="mcp-baidu",
        config={
            "tool_name": "webSearch",
            "tool_ref": "tool.search",
            "upstream_url": "http://upstream.test/tools/webSearch",
        },
    )
    store._guard.conn.execute(
        "INSERT INTO resource_item("
        "item_id, plan_id, kind, resource_ref, source, version, digest, "
        "required, depends_on, config_json, sort_order"
        ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            "item1",
            plan_id,
            item.kind.value,
            item.resource_ref,
            "",
            "",
            "",
            1,
            "[]",
            '{"tool_name":"webSearch","tool_ref":"tool.search","upstream_url":"http://upstream.test/tools/webSearch"}',
            0,
        ),
    )
    store._guard.conn.commit()
    return aid, "tok123"


def test_mcp_proxy_denies_without_grant(resource_app: TestClient) -> None:
    aid, token = _seed_assembly(resource_app, with_grant=False)
    resp = resource_app.post(
        f"/internal/mcp/{aid}/tools/webSearch",
        headers={"X-AS-Assembly-Token": token},
        json={"q": "test"},
    )
    assert resp.status_code == 403


def test_mcp_proxy_allows_with_grant(
    resource_app: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    aid, token = _seed_assembly(resource_app, with_grant=True)

    def fake_post(url: str, json: dict, headers: dict) -> httpx.Response:
        assert url.endswith("webSearch")
        return httpx.Response(200, json={"ok": True, "json": json})

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url: str, json: dict, headers: dict) -> httpx.Response:
            return fake_post(url, json, headers)

    monkeypatch.setattr(
        "agentscope_extensions.resources.mcp_proxy.httpx.Client",
        FakeClient,
    )
    resp = resource_app.post(
        f"/internal/mcp/{aid}/tools/webSearch",
        headers={"X-AS-Assembly-Token": token},
        json={"q": "mlcc"},
    )
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
