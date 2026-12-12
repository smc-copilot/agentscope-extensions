# Native API compatibility test report (P00-08)

- Date: 2026-12-12
- AgentScope commit under audit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Verdict: **PASS_WITH_LIMITATIONS** (static contract only)

## 1. What was done

| Layer | Result |
| --- | --- |
| Static route inventory | **Done** — 127 routes in `agentscope-native-api-matrix.csv` |
| `create_app` / deps / schemas | **Done** — `extension-points.md` |
| Agent CRUD schema shapes | **Done** — create/list/patch/delete + schema v1/v2; **no** `GET /agent/{id}` |
| Live HTTP contract tests against a running instance | **Not run** |

PRD-00 §13: first pass is read-only; no production services, no dependency
reinstall into the host, no AgentScope server start. Live contract tests are
therefore deferred.

## 2. Agent CRUD contract snapshot (static)

| Operation | Method / path | Request | Response |
| --- | --- | --- | --- |
| Schema (deprecated) | `GET /agent/schema` | — | `AgentSchemaResponse` |
| Schema v2 | `GET /agent/schema/v2` | — | `AgentSchemaV2Response` |
| List | `GET /agent/` | — | `ListAgentsResponse` |
| Create | `POST /agent/` | `CreateAgentRequest` | `CreateAgentResponse` (`agent_id`) |
| Update | `PATCH /agent/{agent_id}` | `UpdateAgentRequest` | `AgentView` |
| Delete | `DELETE /agent/{agent_id}` | — | 204 |

Storage model `AgentRecord`: `id`, timestamps, `user_id`, `source`, `data`
(`AgentData` with `name`, `system_prompt`, `chat_config`).

Identity on mutating routes: `Depends(get_current_user_id)` → header
`X-User-ID` (presence only, no verification).

## 3. Limitations / follow-up

1. Stand up a **non-production** AgentScope instance pinned to either
   `v2.0.13` (`2a736ad…`) or `64e1ac65`, then add Extension
   `tests/contract/` calling Agent CRUD + schema.
2. Until that runs, Phase 1 must treat this matrix as a **design input**, not a
   runtime compatibility certificate.
3. Optional extra `agentscope==2.0.13` in Extension `pyproject.toml` is a pin
   declaration only; no import path exercises it today.
