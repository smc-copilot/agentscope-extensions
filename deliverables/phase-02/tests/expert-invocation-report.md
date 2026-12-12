# Expert invocation report (Phase 2 PR-A)

| Item | Verdict | Notes |
|------|---------|-------|
| Unit tests (`test_invocation.py`) | **ENG PASS** | AgentScope HTTP fully mocked via monkeypatch |
| Live model / AgentScope runtime | **BLOCKED** | Requires reachable native API and model credentials |
| OpenAPI paths | **ENG PASS** | `/api/v1/invocations`, session messages wired |
| Schema v6 `invocation` table | **ENG PASS** | `runtime/schema.sql` + migration |
| Controlled client script | **ENG PASS** | `scripts/runtime_invocation_client.py` |

## Identity

Server resolves `native_user_id` via `resolve_native_user_id(employee_id)` — identity
mapping (`employee_id` == native user). Clients must not send native user headers.

## Evidence

```text
pytest tests/unit/test_invocation.py -q
ruff check packages/python/src tests/unit
```