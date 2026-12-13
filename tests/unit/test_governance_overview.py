"""Governance overview: native + governance alignment, source states, paging."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

pytestmark = pytest.mark.unit

OVERVIEW = "/api/v1/expert-governance/overview"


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


def test_native_one_governance_zero_is_unmanaged(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")

    response = client.get(OVERVIEW, headers=_auth(admin_token))
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["native"] == {"state": "ok", "complete": True, "visible_count": 1}
    assert body["governance"] == {
        "state": "ok",
        "complete": True,
        "visible_count": 0,
    }
    assert body["total"] == 1
    assert len(body["items"]) == 1

    row = body["items"][0]
    assert row["agent_id"] == "rec_1"
    assert row["relation"] == "unmanaged"
    assert row["expert"] is None
    # Native display name comes from data.name, never the top-level record.
    assert row["native"]["name"] == "Industry Analyst"
    assert row["native"]["agent_id"] == "rec_1"
    assert row["capabilities"]["can_bind"] is True
    assert row["capabilities"]["can_edit_metadata"] is False
    assert body["capabilities"]["can_bind_existing"] is True


def test_bound_agent_becomes_managed(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Governed", "mode": "bind_existing", "agent_id": "rec_1"},
    )
    assert created.status_code == 201, created.text

    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert body["total"] == 1
    row = body["items"][0]
    assert row["relation"] == "managed"
    assert row["binding_health"] == "HEALTHY"
    assert row["expert"]["name"] == "Governed"
    assert row["native"]["name"] == "Industry Analyst"
    assert row["capabilities"] == {
        "can_bind": False,
        "can_edit_native": True,
        "can_edit_metadata": True,
        "can_debug": True,
        "can_archive": True,
        "can_view_authorizations": True,
        "can_view_subscriptions": True,
        "can_view_resources": True,
    }


def test_shared_read_only_agent_is_restricted(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_shared", user_id="someone-else", name="Shared")
    as_mock.share_all = True

    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    row = next(i for i in body["items"] if i["agent_id"] == "rec_shared")
    assert row["relation"] == "restricted"
    assert row["reason_code"] == "SHARED_READ_ONLY"
    assert row["capabilities"]["can_bind"] is False


def test_archived_history_hidden_until_requested(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Governed", "mode": "bind_existing", "agent_id": "rec_1"},
    ).json()
    client.delete(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(admin_token),
    )

    default = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert default["items"] == []
    assert default["total"] == 0

    with_archived = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"include_archived": True},
    ).json()
    row = with_archived["items"][0]
    assert row["relation"] == "archived"
    assert row["expert"]["status"] == "archived"
    assert row["capabilities"]["can_bind"] is False


def test_governed_agent_missing_from_native_is_not_visible(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Governed", "mode": "bind_existing", "agent_id": "rec_1"},
    )
    as_mock.agents.clear()

    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    row = body["items"][0]
    assert row["relation"] == "not_visible"
    assert row["binding_health"] == "UNHEALTHY"
    assert row["native"] is None


def test_native_unavailable_keeps_governance_rows_unverified(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Governed", "mode": "bind_existing", "agent_id": "rec_1"},
    )
    as_mock.fail_list = True

    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert body["native"]["state"] == "unavailable"
    assert body["native"]["complete"] is False
    assert body["native"]["visible_count"] is None
    assert body["total"] is None
    row = body["items"][0]
    assert row["relation"] == "unverified"
    assert row["binding_health"] == "UNKNOWN"
    assert row["reason_code"] == "NATIVE_UNAVAILABLE"


def test_native_forbidden_state(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    as_mock.list_status = 403
    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert body["native"]["state"] == "forbidden"
    assert body["total"] is None


def test_native_invalid_payload_is_not_an_empty_list(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    as_mock.list_payload_invalid = True
    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert body["native"]["state"] == "invalid"
    assert body["native"]["complete"] is False
    assert body["total"] is None


def test_partial_native_list_marks_health_unknown(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    _seed_native(as_mock, "rec_1", user_id="user-admin", name="Industry Analyst")
    client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Governed", "mode": "bind_existing", "agent_id": "rec_1"},
    )
    as_mock.list_total_override = 9

    body = client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert body["native"]["state"] == "partial"
    assert body["native"]["complete"] is False
    assert body["total"] is None
    row = body["items"][0]
    assert row["relation"] == "managed"
    assert row["binding_health"] == "UNKNOWN"
    assert row["reason_code"] == "NATIVE_PARTIAL"


def test_unmapped_native_identity_reports_unmapped(
    tmp_path: Path,
    mock_verifier: MockJwtVerifier,
    admin_token: str,
    as_mock,
) -> None:
    """Without a validated native mapping we must not claim an empty native set."""
    settings = Settings(
        auth_mode="mock",
        native_identity_mode="forwarded_header",
        mock_token_issuer="agentscope-extensions-mock",
        mock_token_audience="agentscope-extensions",
        mock_jwt_secret="phase1-test-secret-32bytes-minimum!!",
        agentscope_base_url="http://agentscope.test",
        sqlite_path=tmp_path / "unmapped.db",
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
        body = test_client.get(OVERVIEW, headers=_auth(admin_token)).json()
    assert body["native"]["state"] == "unmapped"
    assert body["native"]["visible_count"] is None
    assert body["items"] == []
    assert body["total"] is None


def test_filters_and_pagination(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    for index in range(3):
        _seed_native(
            as_mock,
            f"rec_{index}",
            user_id="user-admin",
            name=f"Native {index}",
        )
    client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Alpha", "mode": "bind_existing", "agent_id": "rec_0"},
    )

    page_one = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"page": 1, "page_size": 2},
    ).json()
    assert page_one["page"] == 1
    assert page_one["page_size"] == 2
    assert page_one["total"] == 3
    assert len(page_one["items"]) == 2

    page_two = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"page": 2, "page_size": 2},
    ).json()
    assert len(page_two["items"]) == 1

    by_relation = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"relation": "managed"},
    ).json()
    assert [i["agent_id"] for i in by_relation["items"]] == ["rec_0"]

    # Searching matches both the native name and the governance name.
    by_native_name = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"q": "Native 2"},
    ).json()
    assert [i["agent_id"] for i in by_native_name["items"]] == ["rec_2"]

    by_expert_name = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"q": "alpha"},
    ).json()
    assert [i["agent_id"] for i in by_expert_name["items"]] == ["rec_0"]


def test_page_size_is_clamped(client: TestClient, admin_token: str) -> None:
    body = client.get(
        OVERVIEW,
        headers=_auth(admin_token),
        params={"page_size": 10_000},
    ).json()
    assert body["page_size"] == 100
