"""Two independent processes on SQLite or isolated local PostgreSQL."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import ActorContext, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

G = "/api/v1/expert-governance"
I_PATH = G + "/create-intents"
identity = "wb-" + os.environ.get("WB_TEST_ID", "parent")
record = {
    "id": identity,
    "user_id": identity,
    "editable": True,
    "source": "native",
    "data": {"name": "Fixture", "system_prompt": "draft only"},
}


def mock(req):
    assert req.method == "GET" and req.url.path == "/agent/"
    return httpx.Response(200, json={"agents": [record], "total": 1})


def app_client(folder):
    dsn = os.environ.get("ATEST_DSN")
    if dsn and (
        urlparse(dsn).hostname != "127.0.0.1" or os.environ.get("WB_ISOLATED") != "1"
    ):
        raise RuntimeError("Use an isolated local Postgres only")
    settings = Settings(
        _env_file=None,
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        sqlite_path=folder / "test.db",
        storage_backend="postgresql" if dsn else "sqlite",
        database_url=dsn,
        redis_url=None,
        member_gate="off",
    )
    agent = AgentScopeClient(
        "http://native.invalid", transport=httpx.MockTransport(mock)
    )
    verifier = MockJwtVerifier(
        secret=settings.mock_jwt_secret,
        issuer=settings.mock_token_issuer,
        audience=settings.mock_token_audience,
    )
    token = verifier.issue(
        subject=identity,
        roles=[Role.PLATFORM_ADMIN],
        name="Fixture",
        actor_context=ActorContext.ADMIN,
    )
    return TestClient(
        create_app(settings, jwt_verifier=verifier, agentscope_client=agent),
        headers={"Authorization": "Bearer " + token},
    )


def wait_for(path):
    end = time.monotonic() + 35
    while not path.exists():
        if time.monotonic() > end:
            raise TimeoutError(path.name)
        time.sleep(0.01)


def worker(folder, n):
    with app_client(folder) as client:
        (folder / ("ready" + n)).touch()
        for j in range(4):
            stem = str(j)
            wait_for(folder / ("go" + stem))
            data = json.loads((folder / ("payload" + stem)).read_text())
            if data.pop("unique_keys", False):
                data["headers"]["Idempotency-Key"] = str(uuid4())
            result = client.request(**data)
            out = folder / ("out" + stem + n)
            out.with_suffix(".tmp").write_text(
                json.dumps([result.status_code, result.json()])
            )
            out.with_suffix(".tmp").replace(out)


def run(folder):
    children = []

    def pair(j, **kwargs):
        stem = str(j)
        (folder / ("payload" + stem)).write_text(json.dumps(kwargs))
        (folder / ("go" + stem)).touch()
        results = []
        for n in ("a", "b"):
            path = folder / ("out" + stem + n)
            wait_for(path)
            results.append(json.loads(path.read_text()))
        return results

    with app_client(folder) as client:
        meta = {"name": "Fixture"}
        op = str(uuid4())
        claim = {"intent_hash": "a" * 64}
        assert (
            client.post(I_PATH, json={"op": op, "meta": meta, **claim}).status_code
            == 201
        )
        r = client.post(G + "/bindings", json={"agent_id": identity, "meta": meta})
        assert r.status_code == 201, r.text
        path = "/api/v1/experts/" + r.json()["expert_id"]
        d = client.get(path + "/workbench").json()["draft"]
        try:
            for n in ("a", "b"):
                children.append(
                    subprocess.Popen([sys.executable, __file__, str(folder), n])
                )
                wait_for(folder / ("ready" + n))
            rows = pair(0, method="POST", url=I_PATH + "/" + op + "/claim", json=claim)
            assert sorted(r[1]["dispatch"] for r in rows) == [False, True], rows
            print("claim winners = 1")
            for j in (1, 2, 3):
                key = str(uuid4())
                payload = dict(
                    method="PUT",
                    url=path + "/draft",
                    json=d,
                    headers={"Idempotency-Key": key},
                )
                payload["unique_keys"] = j != 3
                rows = pair(j, **payload)
                codes = sorted(r[0] for r in rows)
                print("save", j, codes)
                if j != 3:
                    assert codes == [200, 409], rows
                    assert (
                        next(r for r in rows if r[0] == 409)[1]["detail"]["error_code"]
                        == "EDIT_CONFLICT"
                    )
                else:
                    assert codes == [200, 200] and sorted(
                        r[1]["replayed"] for r in rows
                    ) == [False, True], rows
                d = client.get(path + "/workbench").json()["draft"]
                assert d["edit_version"] == j
            assert all(c.wait(timeout=15) == 0 for c in children)
            db = client.app.state.db
            for table in ("workbench_event", "draft_receipt"):
                sql = f"SELECT count(*) AS n FROM {table} WHERE subject=? AND action=?"
                assert (
                    db.execute(
                        sql,
                        (
                            identity,
                            "draft.save" if table == "workbench_event" else "save",
                        ),
                    ).fetchone()["n"]
                    == 3
                )
            print("one head at v3, 3 receipts, 3 saves audited")
        finally:
            for process in children:
                if process.poll() is None:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        worker(Path(sys.argv[1]), sys.argv[2])
    else:
        identity = "wb-" + str(uuid4())
        os.environ["WB_TEST_ID"] = identity[3:]
        record.update(id=identity, user_id=identity)
        with tempfile.TemporaryDirectory() as temp:
            run(Path(temp))
