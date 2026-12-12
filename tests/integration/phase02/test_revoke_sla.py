"""Multi-instance revoke SLA harness (requires ASEXT_IT_P2_API_A/B).

Formal production acceptance remains BLOCKED without real employee identity
(G-02-01/02). This suite measures synthetic multi-instance deny latency.
"""

from __future__ import annotations

import os
import time

import httpx
import pytest

pytestmark = pytest.mark.integration

API_A = os.environ.get("ASEXT_IT_P2_API_A", "").rstrip("/")
API_B = os.environ.get("ASEXT_IT_P2_API_B", "").rstrip("/")
ROUNDS = int(os.environ.get("ASEXT_IT_P2_REVOKE_ROUNDS", "100"))


def _skip_if_missing() -> None:
    if not API_A or not API_B:
        pytest.skip("ASEXT_IT_P2_API_A/B not set")


def _mint(
    client: httpx.Client,
    subject: str,
    roles: list[str],
    *,
    actor_context: str | None = None,
) -> str:
    body: dict = {"subject": subject, "roles": roles, "name": subject}
    if actor_context is not None:
        body["actor_context"] = actor_context
    r = client.post(
        "/api/v1/auth/mock-token",
        json=body,
    )
    r.raise_for_status()
    payload = r.json()
    return payload.get("token") or payload.get("access_token")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.integration
def test_revoke_sla_multi_instance() -> None:
    _skip_if_missing()
    latencies_ms: list[float] = []
    with (
        httpx.Client(base_url=API_A, timeout=30.0, verify=False) as a,
        httpx.Client(
            base_url=API_B,
            timeout=30.0,
            verify=False,
        ) as b,
    ):
        admin = _mint(
            a,
            "p2-admin",
            ["platform_admin"],
            actor_context="admin",
        )
        # Decision engine does not require Expert row; synthetic id is enough.
        expert_id = f"exp_sla_{int(time.time())}"

        for i in range(ROUNDS):
            subject = f"p2-emp-{i}"
            emp_tok = _mint(
                a,
                subject,
                ["employee"],
                actor_context="runtime",
            )
            grant = a.post(
                f"/api/v1/experts/{expert_id}/grants",
                headers=_auth(admin),
                json={
                    "subject_type": "employee",
                    "subject_id": subject,
                    "permission": "expert:invoke",
                },
            )
            assert grant.status_code in (200, 201), grant.text
            grant_id = grant.json()["grant_id"]
            # both instances allow
            for client in (a, b):
                d = client.get(
                    f"/api/v1/authz/experts/{expert_id}",
                    headers=_auth(emp_tok),
                )
                assert d.status_code == 200
                assert d.json()["invoke"]["result"] == "ALLOW"
            t0 = time.perf_counter()
            rev = a.delete(
                f"/api/v1/grants/{grant_id}",
                headers=_auth(admin),
            )
            assert rev.status_code in (200, 204), rev.text
            # wait until BOTH deny/revoked
            deadline = t0 + 1.0
            denied_both = False
            while time.perf_counter() < deadline:
                results = []
                for client in (a, b):
                    d = client.get(
                        f"/api/v1/authz/experts/{expert_id}",
                        headers=_auth(emp_tok),
                    )
                    results.append(d.json()["invoke"]["result"])
                if all(r in ("DENY", "REVOKED", "EXPIRED") for r in results):
                    denied_both = True
                    break
                time.sleep(0.01)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            latencies_ms.append(elapsed_ms)
            assert denied_both, (
                f"round {i} not denied on both within 1s ({elapsed_ms}ms)"
            )
            assert elapsed_ms <= 1000.0

    print(
        f"revoke_sla rounds={ROUNDS} max_ms={max(latencies_ms):.2f} "
        f"p95_ms={sorted(latencies_ms)[int(0.95 * (ROUNDS - 1))]:.2f}"
    )
