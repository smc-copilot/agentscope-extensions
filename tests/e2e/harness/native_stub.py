#!/usr/bin/env python3
"""Native AgentScope stub for the PRD-01 V1.1 governance E2E harness.

Serves the slice of the native Agent API that the Extension adapter and the
composed console actually touch, and counts every call so a spec can assert
what was *not* done: taking an already-visible agent under governance must
never POST, PATCH or DELETE anything natively.

Two traps are seeded on purpose:

- record ids are random per run, so nothing downstream can hardcode one or
  derive it from a display name;
- every record carries a nested ``data.id`` that differs from the record id,
  and one extra record is seeded whose record id *is* another record's
  ``data.id`` while sharing its display name. Code that matches the nested id
  resolves to a read-only share where binding is refused, instead of silently
  binding the wrong agent.

Run standalone::

    python native_stub.py --port 18092
"""

from __future__ import annotations

import argparse
import json
import secrets
import threading
from collections import Counter
from typing import Any

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request, Response

ADMIN_USER = "native-admin"
DEVELOPER_USER = "native-dev"
EMPLOYEE_USER = "native-employee"
PEER_USER = "native-peer"

# Fields the native list endpoint discloses. ``shared_with`` is bookkeeping
# for the stub and stays out of every response the client can see.
PUBLIC_FIELDS = ("id", "user_id", "source", "editable", "data")


def _rid() -> str:
    return f"rec_{secrets.token_hex(5)}"


def _record(
    record_id: str,
    *,
    user_id: str,
    name: str,
    editable: bool,
    shared_with: tuple[str, ...] = (),
    source: str = "native",
) -> dict[str, Any]:
    return {
        "id": record_id,
        "user_id": user_id,
        "source": source,
        "editable": editable,
        "shared_with": list(shared_with),
        "data": {
            "id": f"data_{record_id}",
            "name": name,
            "system_prompt": f"Test prompt for {record_id}",
            "chat_config": {
                "context_config": {},
                "react_config": {},
                "invite_config": {},
            },
        },
    }


def build_seed() -> list[dict[str, Any]]:
    """Fresh records with new random ids on every reset."""
    sales = _rid()
    return [
        _record(sales, user_id=ADMIN_USER, name="Sales Analyst", editable=True),
        _record(_rid(), user_id=ADMIN_USER, name="Pricing Advisor", editable=True),
        # Same display name as the admin's own agent, and its record id is
        # that agent's nested data.id.
        _record(
            f"data_{sales}",
            user_id=PEER_USER,
            name="Sales Analyst",
            editable=False,
            shared_with=(ADMIN_USER,),
        ),
        _record(_rid(), user_id=DEVELOPER_USER, name="Dev Sandbox", editable=True),
        _record(
            _rid(), user_id=EMPLOYEE_USER, name="Employee Scratchpad", editable=True
        ),
    ]


def _route_label(path: str) -> str:
    """Collapse ids so ``/agent/<id>`` counts as one route, not one per agent."""
    if path == "/agent/schema/v2":
        return path
    if path.startswith("/agent/") and path != "/agent/":
        return "/agent/{agent_id}"
    return path


class StubState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.records: dict[str, dict[str, Any]] = {}
        self.counters: Counter[str] = Counter()
        self.writes: list[dict[str, Any]] = []
        self.identities: Counter[str] = Counter()
        self.missing_identity = 0
        self.reset_all()

    def reset_all(self) -> None:
        with self._lock:
            self.records = {record["id"]: record for record in build_seed()}
            self.counters = Counter()
            self.writes = []
            self.identities = Counter()
            self.missing_identity = 0

    def reset_metrics(self) -> None:
        """Clear counters only; seeded ids survive so a spec can keep using them."""
        with self._lock:
            self.counters = Counter()
            self.writes = []
            self.identities = Counter()
            self.missing_identity = 0

    def count(self, method: str, label: str) -> None:
        with self._lock:
            self.counters[f"{method} {label}"] += 1

    def note_identity(self, user_id: str | None) -> None:
        with self._lock:
            if user_id:
                self.identities[user_id] += 1
            else:
                self.missing_identity += 1

    def note_write(
        self,
        method: str,
        label: str,
        user_id: str,
        body: Any = None,
    ) -> None:
        with self._lock:
            self.writes.append(
                {
                    "method": method,
                    "route": label,
                    "user_id": user_id,
                    "body": body,
                }
            )

    def visible(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                record
                for record in self.records.values()
                if record["user_id"] == user_id or user_id in record["shared_with"]
            ]

    def add(self, record: dict[str, Any]) -> None:
        with self._lock:
            self.records[record["id"]] = record

    def remove(self, record_id: str) -> None:
        with self._lock:
            self.records.pop(record_id, None)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            write_counts = Counter(
                f"{write['method']} {write['route']}" for write in self.writes
            )
            return {
                "counters": dict(self.counters),
                "writes": {
                    "total": len(self.writes),
                    "by_route": dict(write_counts),
                    "calls": list(self.writes),
                },
                "identities": {
                    "by_user": dict(self.identities),
                    "missing_user_id": self.missing_identity,
                },
                "agents": {"total": len(self.records)},
            }

    def records_snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(record) for record in self.records.values()]


state = StubState()
app = FastAPI(title="AgentScope native stub (E2E harness)", version="1.1.0")


@app.middleware("http")
async def count_calls(request: Request, call_next):  # noqa: ANN001, ANN201
    path = request.url.path
    if not path.startswith("/__"):
        state.count(request.method, _route_label(path))
    return await call_next(request)


def _public(record: dict[str, Any]) -> dict[str, Any]:
    return {field: record[field] for field in PUBLIC_FIELDS}


def _require_user(x_user_id: str | None) -> str:
    """The caller's native identity. A missing one is an error, not a guest."""
    user = (x_user_id or "").strip()
    state.note_identity(user or None)
    if not user:
        raise HTTPException(status_code=401, detail="X-User-ID required")
    return user


async def _json_body(request: Request) -> dict[str, Any]:
    """Parse the body by hand so the request shape stays a stub concern."""
    raw = await request.body()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="body must be JSON") from None
    return payload if isinstance(payload, dict) else {}


def _visible_record(user: str, agent_id: str) -> dict[str, Any]:
    for record in state.visible(user):
        if record["id"] == agent_id:
            return record
    raise HTTPException(status_code=404, detail="agent not found")


@app.get("/agent/schema/v2")
def agent_schema_v2() -> dict[str, Any]:
    return {
        "schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "title": "Name"},
                "system_prompt": {"type": "string", "title": "System prompt"},
            },
            "required": ["name"],
        }
    }


@app.get("/agent/")
def list_agents(
    x_user_id: str | None = Header(default=None, alias="X-User-ID"),
) -> dict[str, Any]:
    user = _require_user(x_user_id)
    agents = [_public(record) for record in state.visible(user)]
    return {"agents": agents, "total": len(agents)}


@app.post("/agent/", status_code=201)
async def create_agent(
    request: Request,
    x_user_id: str | None = Header(default=None, alias="X-User-ID"),
) -> dict[str, str]:
    user = _require_user(x_user_id)
    body = await _json_body(request)
    state.note_write("POST", "/agent/", user, body)
    name = str(body.get("name") or "Unnamed agent")
    record = _record(_rid(), user_id=user, name=name, editable=True)
    state.add(record)
    return {"agent_id": record["id"]}


@app.patch("/agent/{agent_id}")
async def update_agent(
    agent_id: str,
    request: Request,
    x_user_id: str | None = Header(default=None, alias="X-User-ID"),
) -> dict[str, Any]:
    user = _require_user(x_user_id)
    body = await _json_body(request)
    state.note_write("PATCH", "/agent/{agent_id}", user, {"agent_id": agent_id, **body})
    record = _visible_record(user, agent_id)
    if not record["editable"] or record["user_id"] != user:
        raise HTTPException(status_code=403, detail="agent is read-only for this user")
    if "name" in body:
        record["data"]["name"] = str(body["name"])
    return _public(record)


@app.delete("/agent/{agent_id}", status_code=204)
def delete_agent(
    agent_id: str,
    x_user_id: str | None = Header(default=None, alias="X-User-ID"),
) -> Response:
    user = _require_user(x_user_id)
    state.note_write("DELETE", "/agent/{agent_id}", user, {"agent_id": agent_id})
    record = _visible_record(user, agent_id)
    if record["user_id"] != user:
        raise HTTPException(status_code=403, detail="not the owner")
    state.remove(agent_id)
    return Response(status_code=204)


# --- harness introspection (never counted, never proxied to the browser) ---


@app.get("/__health")
def health() -> dict[str, str]:
    return {"status": "ok", "role": "native-stub"}


@app.get("/__metrics")
def metrics() -> dict[str, Any]:
    return state.snapshot()


@app.post("/__metrics/reset")
def reset_metrics() -> dict[str, Any]:
    state.reset_metrics()
    return state.snapshot()


@app.post("/__reset")
def reset_all() -> dict[str, Any]:
    """New random ids and a clean counter set — a spec may reseed between runs."""
    state.reset_all()
    return {"agents": state.records_snapshot()}


@app.get("/__agents")
def seeded_agents() -> dict[str, Any]:
    """Full records, including ``shared_with``, so a spec can derive expectations."""
    return {
        "agents": state.records_snapshot(),
        "users": {
            "admin": ADMIN_USER,
            "developer": DEVELOPER_USER,
            "employee": EMPLOYEE_USER,
            "peer": PEER_USER,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18092)
    parser.add_argument("--log-level", default="warning")
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)


if __name__ == "__main__":
    main()
