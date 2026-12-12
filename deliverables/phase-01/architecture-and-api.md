# Architecture and API

```text
Admin/ExpertDev → Expert Console → Extension Expert API (mock|forwarded principal)
                                      │
                                      ▼ Basic service account + Origin + Accept: application/json
                                   nginx :18081  →  X-User-ID=$remote_user  →  AgentScope API v2.0.13
Admin/ExpertDev ── debug_url /chat/{record_id} ──► nginx (Accept: text/html) → Native Web UI
```

## Key contracts

- Expert `agent_id` = AgentScope list **record `id`** (not nested `data.id`).
- Outbound identity mode: `gateway_service_account` (Basic) or `forward_subject` (`X-User-ID`).
- Soft archive never deletes the native Agent.
- Create is not idempotent; failed create may leave `orphan_agents` if cleanup fails.

## API surface

See `contracts/expert-api-v1.yaml` (must match FastAPI paths via `scripts/check_openapi.py`).
