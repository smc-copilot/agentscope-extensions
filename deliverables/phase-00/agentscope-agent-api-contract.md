# AgentScope Agent API contract (FR-00-04)

- Date: 2026-12-12
- AgentScope commit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Extension consumer: `packages/python/.../adapters/agentscope/client.py` @ Extension `ceddf68`

## Phase 1 used surface

| Operation | Method / Path | Auth dependency | Extension use | Evidence |
| --- | --- | --- | --- | --- |
| Schema v2 | `GET /agent/schema/v2` | none | optional schema probe | `_router/_agent.py` `get_agent_schema_v2` |
| List agents | `GET /agent/` | `Depends(get_current_user_id)` → `X-User-ID` | bind-existing visibility / health | `list_agents` |
| Create agent | `POST /agent/` | `X-User-ID` | `create_agent` mode | `create_agent` → `CreateAgentResponse.agent_id` |
| Update agent | `PATCH /agent/{agent_id}` | `X-User-ID` + access | **not called** by Phase 1 Expert API | present in native |
| Delete agent | `DELETE /agent/{agent_id}` | `X-User-ID` + access | orphan cleanup only | `AgentScopeClient.delete_agent` |

Identity header is **not** authentication in AgentScope; comments in
`app/deps.py` state temporary header identity pending JWT.

## Debug jump (native Web UI)

| Item | Value | Evidence |
| --- | --- | --- |
| Route | `/chat/:agentId?/:sessionId?/:memberId?` | `examples/web_ui/frontend/src/App.tsx` |
| Extension default | `ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE=/chat/{agent_id}` | `config.py`, Expert `debug_url` |
| Unit proof | create expert → `debug_url` ends with `/chat/{agent_id}` | `tests/unit/test_experts.py` |

## Errors / timeouts

| Concern | Extension behavior |
| --- | --- |
| Transport / HTTP ≥400 | `AgentScopeError` → Expert API 502/mapped status |
| Create then SQLite fail | best-effort `delete_agent` compensation |
| Soft-delete Expert | archives Extension row; does **not** delete native Agent by default |

## Test evidence class

| Class | Status |
| --- | --- |
| Unit MockTransport against client | PASS (`tests/unit`) |
| Live AgentScope HTTP at pinned commit | **Not run** this closeout → LIMITATION |
| OpenAPI for Extension Expert API | `packages/contracts/openapi/expert-api-v1.yaml` |

Risk: MockTransport ≠ production AgentScope; deploy must re-verify create/list/delete against the chosen pin.
