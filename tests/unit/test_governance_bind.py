"""bind_existing: visibility re-check, ownership, idempotency and conflicts."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

pytestmark = pytest.mark.unit


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _seed_native(as_mock, agent_id: str, *, user_id: str, name: str) -> None:
    as_mock.agents[agent_id] = {
        "id": agent_id,
        "user_id": user_id,
        "editable": True,
        "source": "native",
        "data": {"id": f"data_{agent_id}", "name": name},
    }


def _bind(client: TestClient, token: str, **overrides) -> httpx.Response:
    body = {"name": "Governed", "mode": "bind_existing", "agent_id": "rec_1"}
    body.update(overrides)
    return client.post("/api/v1/experts", headers=_auth(token), json=body)


def test_first_bind_201_then_same_intent_replay_200(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")

    first = _bind(client, admin_token)
    assert first.status_code == 201, first.text
    expert_id = first.json()["expert_id"]

    replay = _bind(client, admin_token)
    assert replay.status_code == 200, replay.text
    assert replay.json()["expert_id"] == expert_id

    # No native writes for either call.
    assert as_mock.create_calls == []
    assert as_mock.delete_calls == []

    listed = client.get("/api/v1/experts", headers=_auth(admin_token)).json()
    assert len([e for e in listed if e["agent_id"] == "rec_1"]) == 1


def test_different_intent_returns_binding_conflict(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    assert _bind(client, admin_token).status_code == 201

    conflict = _bind(client, admin_token, name="Different Intent")
    assert conflict.status_code == 409
    detail = conflict.json()["detail"]
    assert detail["error_code"] == "BINDING_CONFLICT"
    assert "expert_id" not in detail or detail["agent_id"] == "rec_1"


def test_out_of_scope_binding_conflict_hides_owner(
    client: TestClient,
    admin_token: str,
    developer_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    assert _bind(client, admin_token).status_code == 201

    # The agent is handed over natively, but the governance relation still
    # belongs to the admin and must not be described to the new native owner.
    as_mock.agents["rec_1"]["user_id"] = "user-dev"
    denied = _bind(client, developer_token)
    assert denied.status_code == 409
    detail = denied.json()["detail"]
    assert detail["error_code"] == "BINDING_CONFLICT"
    assert "expert_id" not in detail
    assert "owner_id" not in detail


def test_shared_only_agent_refused_even_when_editable(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="someone-else", name="Shared")
    as_mock.share_all = True

    denied = _bind(client, admin_token)
    assert denied.status_code == 403
    assert denied.json()["detail"]["error_code"] == "SHARED_AGENT_NOT_BINDABLE"


def test_archived_history_blocks_rebind(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    created = _bind(client, admin_token).json()
    client.delete(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(admin_token),
    )

    again = _bind(client, admin_token)
    assert again.status_code == 409
    assert again.json()["detail"]["error_code"] == "ARCHIVED_HISTORY"


def test_invisible_agent_keeps_legacy_error_code(
    client: TestClient,
    admin_token: str,
) -> None:
    denied = _bind(client, admin_token, agent_id="missing")
    assert denied.status_code == 400
    assert denied.json()["detail"]["error_code"] == "AGENT_NOT_VISIBLE"


def test_incomplete_native_list_refuses_to_infer_invisibility(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    as_mock.list_total_override = 7
    denied = _bind(client, admin_token, agent_id="rec_unknown")
    assert denied.status_code == 409
    assert denied.json()["detail"]["error_code"] == "NATIVE_UNVERIFIED"


def test_native_unavailable_blocks_bind(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    as_mock.fail_list = True
    denied = _bind(client, admin_token)
    assert denied.status_code == 502
    assert denied.json()["detail"]["error_code"] == "AGENTSCOPE_UNAVAILABLE"


def test_unmapped_native_identity_blocks_bind(
    tmp_path: Path,
    mock_verifier: MockJwtVerifier,
    admin_token: str,
    as_mock,
) -> None:
    settings = Settings(
        auth_mode="mock",
        native_identity_mode="forwarded_header",
        mock_token_issuer="agentscope-extensions-mock",
        mock_token_audience="agentscope-extensions",
        mock_jwt_secret="phase1-test-secret-32bytes-minimum!!",
        agentscope_base_url="http://agentscope.test",
        sqlite_path=tmp_path / "unmapped-bind.db",
    )
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    app = create_app(
        settings,
        jwt_verifier=mock_verifier,
        agentscope_client=AgentScopeClient(
            settings.agentscope_base_url,
            transport=httpx.MockTransport(as_mock.handler),
        ),
        sqlite_path=settings.sqlite_path,
    )
    with TestClient(app) as test_client:
        denied = _bind(test_client, admin_token)
    assert denied.status_code == 409
    assert denied.json()["detail"]["error_code"] == "NATIVE_IDENTITY_UNMAPPED"


def test_concurrent_bind_rereads_after_unique_violation(
    client: TestClient,
    admin_token: str,
    as_mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The database arbitrates; the loser re-reads instead of writing twice."""
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    winner = _bind(client, admin_token)
    assert winner.status_code == 201

    from agentscope_extensions.experts import store as store_mod

    original = store_mod.ExpertStore.active_binding_for_agent
    calls = {"n": 0}

    def blind(self, agent_id: str):  # noqa: ANN001, ANN202
        calls["n"] += 1
        if calls["n"] == 1:
            return None  # simulate the pre-check racing the other writer
        return original(self, agent_id)

    monkeypatch.setattr(store_mod.ExpertStore, "active_binding_for_agent", blind)
    loser = _bind(client, admin_token)
    assert loser.status_code == 200
    assert loser.json()["expert_id"] == winner.json()["expert_id"]


def test_unique_index_rejects_second_active_binding(tmp_path: Path) -> None:
    from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
    from agentscope_extensions.experts.models import Expert, new_id, utc_now
    from agentscope_extensions.experts.store import ExpertStore

    conn = connect(tmp_path / "unique.db")
    migrate(conn)
    store = ExpertStore(ConnectionGuard(conn))
    now = utc_now()

    def _expert() -> Expert:
        return Expert(
            expert_id=new_id("exp"),
            agent_id="rec_dup",
            name="Dup",
            owner_id="user-admin",
            created_at=now,
            updated_at=now,
        )

    store.create_expert(_expert())
    with pytest.raises(sqlite3.IntegrityError):
        store.create_expert(_expert())
    conn.close()
