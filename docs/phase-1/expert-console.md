# Phase 1: Expert Console

- Status: implemented on `feature/phase-1-expert-console`
- Product goal: **enterprise Expert management**, not an identity product
- Baseline: product stage baseline V1.2 §7 + Phase 0 `phase-01-input-baseline.md`

## Identity boundary (corrected)

| Layer | Responsibility | Owner |
| --- | --- | --- |
| User authentication | Casdoor login, JWT authenticity, principal parse | **AgentScope native identity** |
| Expert management | CRUD, taxonomy, Agent binding | **agentscope-extensions** |
| Expert authz | create/update/archive permission from trusted principal | Extension consumes verified context |

Extension **does not** re-implement Casdoor OIDC callbacks, JWKS validators, or
login pages. See [`identity-boundary.md`](./identity-boundary.md).

Auth modes in this repo:

| `ASEXT_AUTH_MODE` | Meaning |
| --- | --- |
| `mock` | Local/unit tests: HS256 Bearer minted by Extension |
| `forwarded` | Production path: AgentScope forwards `X-AS-*` + proof secret |

## Components

| Piece | Location |
| --- | --- |
| Expert API | `packages/python` — FastAPI `agentscope_extensions.api.app:create_app` |
| Console | `packages/console` — Vite + React |
| OpenAPI | `packages/contracts/openapi/expert-api-v1.yaml` |
| SQLite schema | `packages/python/src/agentscope_extensions/experts/schema.sql` |

## Run API (mock)

```bash
pip install -e ".[dev]"
set ASEXT_AUTH_MODE=mock
set ASEXT_AGENTSCOPE_BASE_URL=http://127.0.0.1:3000
set ASEXT_NATIVE_UI_BASE_URL=http://127.0.0.1:3000
set ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE=/chat/{agent_id}
agentscope-extensions-api
```

Issue a mock token:

```python
from agentscope_extensions.auth import MockJwtVerifier, Role
from agentscope_extensions.config import get_settings
s = get_settings()
v = MockJwtVerifier(s.mock_jwt_secret, s.mock_token_issuer, s.mock_token_audience)
print(v.issue(subject="dev1", roles=[Role.EXPERT_DEVELOPER], name="Dev"))
```

Or `POST /api/v1/auth/mock-token` when `ASEXT_AUTH_MODE=mock`.

## Run API (forwarded — integration with AgentScope)

```bash
set ASEXT_AUTH_MODE=forwarded
set ASEXT_IDENTITY_FORWARD_SECRET=<shared-with-agentscope-gateway>
```

Required headers from AgentScope / gateway:

- `X-AS-Identity-Proof`
- `X-AS-User-Subject`
- optional `X-AS-User-Roles`, `X-AS-User-Name`

Client-supplied `X-User-ID` is never authentication and must not override subject.

## Run Console

```bash
cd packages/console
npm install
npm run dev
```

Paste the mock JWT on the login page (dev). Dev server proxies `/api` to `:8080`.

## Native debug jump (S1-07)

Default template matches AgentScope web UI v2.0.13: `/chat/{agent_id}`.

- `ASEXT_NATIVE_UI_BASE_URL`
- `ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE`

Native Agent config stays in AgentScope; Extension stores Expert metadata + binding.

## Soft delete

`DELETE /api/v1/experts/{id}` archives (`status=archived`, `deleted_at` set).
List excludes archived unless `include_archived=true`.

## Acceptance map

| ID | Covered by |
| --- | --- |
| S1-01 list | Console list + `GET /api/v1/experts` |
| S1-02 search | `q` query |
| S1-03 taxonomy | `/api/v1/taxonomies/*` + Console page |
| S1-04 create/bind | create modes + orphan Agent cleanup on persist failure |
| S1-05 binding persist | SQLite experts table (transactional) |
| S1-06 health | detail `binding_healthy` |
| S1-07 debug jump | `debug_url` → `/chat/{agent_id}` |
| S1-08 native config | adapter creates/binds agent only; no prompt copy back |
| S1-09 authz | consume trusted principal; 401/403; reject spoofed `X-User-ID` |
| S1-10 native UI gate | AgentScope gateway / native deployment (not Extension Casdoor) |
| S1-11 mono-repo | all under `agentscope-extensions` |

## CI

Workflow file: [`ci-workflow.proposed.yml`](./ci-workflow.proposed.yml).
Apply under `.github/workflows/ci.yml` with an account that has `workflow` OAuth scope.
