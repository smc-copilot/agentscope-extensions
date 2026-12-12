# Phase 1: Expert Console

- Status: implemented on `feature/phase-1-expert-console`
- Baseline: product stage baseline V1.2 §7 + Phase 0 `phase-01-input-baseline.md`
- Auth default: `ASEXT_AUTH_MODE=mock` (switch to `casdoor` when JWKS is ready)

## Components

| Piece | Location |
| --- | --- |
| Expert API | `packages/python` — FastAPI app `agentscope_extensions.api.app:create_app` |
| Console | `packages/console` — Vite + React |
| OpenAPI | `packages/contracts/openapi/expert-api-v1.yaml` |
| SQLite schema | `packages/python/src/agentscope_extensions/experts/schema.sql` |

## Run API (Mock JWT)

```bash
pip install -e ".[dev]"
set ASEXT_AUTH_MODE=mock
set ASEXT_CASDOOR_ISSUER=https://casdoor.test
set ASEXT_CASDOOR_AUDIENCE=agentscope-extensions
set ASEXT_AGENTSCOPE_BASE_URL=http://127.0.0.1:3000
agentscope-extensions-api
```

Issue a mock token in Python:

```python
from agentscope_extensions.auth import MockJwtVerifier, Role
from agentscope_extensions.config import get_settings
s = get_settings()
v = MockJwtVerifier(s.mock_jwt_secret, s.casdoor_issuer, s.casdoor_audience)
print(v.issue(subject="dev1", roles=[Role.EXPERT_DEVELOPER], name="Dev"))
```

## Run Console

```bash
cd packages/console
npm install
npm run dev
```

Paste the mock JWT on the login page. Dev server proxies `/api` to `:8080`.

## Casdoor mode

Set:

- `ASEXT_AUTH_MODE=casdoor`
- `ASEXT_CASDOOR_ISSUER`
- `ASEXT_CASDOOR_AUDIENCE`
- `ASEXT_CASDOOR_JWKS_URL`

JWT must include `iss`, `aud`, `exp`, `nbf`, `sub`, and `roles` containing
`platform_admin` and/or `expert_developer`. Client `X-User-ID` cannot override
`sub`.

## Native Web UI gateway (S1-10)

Extension does not patch AgentScope core. Deploy the native UI behind the same
Casdoor gateway and deny ordinary employees. Debug jump URL template:

- `ASEXT_NATIVE_UI_BASE_URL`
- `ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE` (default `/agents/{agent_id}`)

## Acceptance map

| ID | Covered by |
| --- | --- |
| S1-01 list | Console list + `GET /api/v1/experts` |
| S1-02 search | `q` query |
| S1-03 taxonomy | `/api/v1/taxonomies/*` + Console page |
| S1-04 create/bind | create modes |
| S1-05 binding persist | SQLite experts table |
| S1-06 health | detail `binding_healthy` |
| S1-07 debug jump | `debug_url` |
| S1-08 native config | adapter creates agent only; no prompt copy back |
| S1-09 authz | unit tests for 401/403/X-User-ID |
| S1-10 native UI gate | gateway checklist above |
| S1-11 mono-repo | all under `agentscope-extensions` |
