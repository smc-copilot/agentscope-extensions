# Native capabilities — Phase 03 path selection

## Verified AgentScope workspace APIs (v2.0.13 adapter)

| Capability | Native route (adapter) | Phase 3 use |
| --- | --- | --- |
| List session skills | `GET /workspace/skill` | Idempotent skill push |
| Upload skill package | `POST /workspace/skill/upload` | **Primary Skill path (chosen)** |
| Workspace MCP | `POST /workspace/mcp` | Proxy URL to Extension |
| Chat / sessions | Phase 2 `InvocationService` | Assembly hook before chat |

References: `packages/python/src/agentscope_extensions/adapters/agentscope/client.py`
(`list_workspace_skills`, `upload_workspace_skill`, `add_workspace_mcp`).

## Paths not used in P0

| Path | Decision |
| --- | --- |
| Shared RO directory mount | **Not used** — runsc/mount policy BLOCKED |
| SkillHub pull | Documented only; no live SkillHub in harness |
| Casdoor / employee forward changes | Out of scope (Phase 2) |

## BLOCKED native proofs

- Live WeKnora MCP and data-scope delegation
- Four attachment Skills for industry analyst (identifiers unconfirmed)
- Production egress / baidu `webSearch` contract in sandbox