# AgentScope native extension points (P00-08)

- Date: 2026-12-12
- Audited commit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Source: `d:\git\agents-platform\agentscope\src\agentscope\app\_app.py`

## 1. Public surface

| Symbol | Export | Notes |
| --- | --- | --- |
| `create_app` | `agentscope.app` | Primary embed entry. **Not** re-exported from top-level `agentscope`. |
| `SubAgentTemplate` | `agentscope.app` | Custom sub-agent templates |

Routers under `_router/`, `deps.py` providers, and most of `access/`,
`storage/`, `hub/`, `channel/`, `message_bus/`, `workspace_manager/` are
importable but **not** listed in `app.__all__`. Prefer documented constructor
hooks over private `_` modules.

## 2. `create_app` composition (signature, abbreviated)

Required: `storage`, `message_bus`, `workspace_manager`.

Key optional hooks used by an enterprise Extension:

| Parameter | Default | Extension use |
| --- | --- | --- |
| `resource_access_policy` | `DenyAllResourceAccessPolicy()` | Plug Casdoor / IAM share policy (Phase 2 of stage baseline) |
| `extra_middlewares` | `None` | **Only** place to attach real HTTP auth (JWT/OIDC) without patching core |
| `extra_credentials` | `None` | Register enterprise credential types |
| `extra_agent_middlewares` / `extra_agent_tools` | `None` | Per-invocation agent hooks |
| `custom_subagent_templates` / `custom_agent_cls` | `None` | Custom agent assembly |
| `mcp_hubs` / `skill_hubs` | `None` | Enterprise hubs |
| `channels` | `None` | Channel adapters |
| `allowed_stdio_commands` | `None` (allow all) | Harden stdio MCP |
| `download_secret` | random | File / ASR token HMAC |
| `knowledge_base_manager` | `None` | Disable native RAG by leaving unset (product baseline) |

`create_app` installs **no built-in auth middleware**. Identity is the
`X-User-ID` header via `get_current_user_id` (temporary; comments say JWT later).

Routers are included with **no extra prefix**; the host may mount the app under
`/agentscope`.

## 3. Adapter mapping recommendation (Phase 1 minimum)

| Extension need | Prefer | Avoid |
| --- | --- | --- |
| Create / list / update / delete Agent | `POST/GET/PATCH/DELETE /agent/` + schema endpoints | Patching `_router/_agent.py` |
| Read Agent schema for Console forms | `GET /agent/schema/v2` | Scraping Web UI |
| Session for debug jump | `POST /sessions/` then native UI URL | Inventing a parallel session store in core |
| Identity | Gateway / `extra_middlewares` verifying Casdoor JWT, then set trusted `X-User-ID` | Trusting raw client `X-User-ID` |
| Cross-owner share | Subclass `ResourceAccessPolicyBase` with indexed lookups | Default `list_accessible` → Python filter on large grant sets |
| Isolation | Control `workspace_id` at Extension; reject untrusted explicit ids under `PER_SESSION` | Passing client-supplied workspace ids straight through |

Full route matrix: `agentscope-native-api-matrix.csv` (127 routes).

## 4. Private-module risk

If future adapter code imports `agentscope.app._router.*` or other `_` modules,
record each import in Phase 1 ADRs. Those paths are upgrade-fragile. Prefer
HTTP calls to the mounted app or the public constructor hooks above.
