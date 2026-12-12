# Phase 1 input baseline (P00-11)

- Date: 2026-12-12
- Consumes: native API matrix, route decisions, version matrix, adapter
  NOT_FOUND closure
- Does **not** authorise starting Phase 1 until the project owner signs the
  stage verdict (see `../README.md`)

## 1. Frozen inputs for 《专家管理基础产品》

### 1.1 Expert minimum data model (proposal)

| Field | Notes |
| --- | --- |
| `expert_id` | Extension-owned primary key |
| `agent_id` | Native AgentScope agent id (association, **do not copy** `AgentData` / prompt) |
| `name`, `description` | Extension metadata |
| `owner_id` | Casdoor `sub` (verified) |
| `status` | e.g. draft / active / archived |
| `category` / `folder` / `tags` | Extension-owned taxonomy |
| timestamps | created / updated |

Native Agent configuration (model, credential, skill, MCP, workspace, chat)
stays in AgentScope. Extension stores the binding and portal metadata only.

### 1.2 Expert CRUD API (Extension-owned)

| Operation | Notes |
| --- | --- |
| List / search / filter | Extension DB |
| Create blank or bind existing Agent | On create-with-new-agent: call native `POST /agent/` then persist binding |
| Get detail + binding health | Health = native agent still resolvable for owner |
| Update metadata | Extension only |
| Manage category / folder / tags | Extension only |

**Out of Phase 1:** full RBAC matrices, Redis `auth_epoch`, enterprise
Workspace isolation, Octop invoke, cost, Bundle publish market UI.

### 1.3 Agent create / associate

- Create: Extension → native `POST /agent/` with trusted server-side user id
- Associate: validate `agent_id` via native `GET /agent/` list (no get-by-id)
- Schema for forms: native `GET /agent/schema/v2`

### 1.4 Native debug jump

Authorised developer opens native Web UI for the bound `agent_id` / session.
Exact URL template depends on deployment mount prefix (often `/agentscope`).
Native UI must sit behind Casdoor; ordinary employees blocked
(stage baseline V1.2 §7.1).

### 1.5 Identity trust boundary (corrected under PRD-00 V1.1)

| Requirement | Phase 1 |
| --- | --- |
| Casdoor OIDC / JWT authenticity | **AgentScope native / gateway** (not Extension) |
| Extension consumes trusted principal | Required (`forwarded` or test `mock`) |
| Roles: platform admin + expert developer | Required (Expert authz) |
| Expert CRUD role check | Required |
| External `X-User-ID` overrides verified identity | **Forbidden** |
| Redis auth epoch / 1s revoke SLA | Deferred to stage 2 |

See `deliverables/phase-00/trusted-identity-context-contract.md`.
Never rely on raw client `X-User-ID` as authentication.

### 1.6 Frontend

- Lives in Extension repo (e.g. future `packages/console`), independently
  built and deployed
- **Not started** as of this audit; do not claim otherwise

### 1.7 Migration strategy

- Extension owns Expert tables (PostgreSQL expected later; Phase 1 may start
  with an approved lightweight store if owner agrees)
- No AgentScope schema migration
- No dual-write of Agent prompt/config into Extension

### 1.8 Test environment dependencies for Phase 1

| Dependency | Need |
| --- | --- |
| AgentScope non-prod at pinned commit | Required for contract tests |
| Casdoor test tenant | Required for SSO/JWT |
| Extension CI (already present) | Extend with frontend + Expert API jobs when code lands |
| Redis / OpenSandbox / Octop 8091 | **Not** required to start Phase 1 coding; required later for stages 2 / 4A |

## 2. AgentScope pins to carry forward

| Role | Pin |
| --- | --- |
| Production candidate | `v2.0.13` @ `2a736ad65c8be91f59717bb6093af0d8f7633a98` |
| Audit / tracking tree used here | `64e1ac65338a71e6f115461d03938d3eca522dbf` (`2.0.14dev`) |

## 3. Known issues Phase 1 must respect

- Native API has **no** HTTP auth — Extension / gateway mandatory
- KI-03 (explicit workspace id) — do not accept untrusted workspace ids even if
  Session APIs are touched for debug helpers
- Historical 43/1029 adapter — **not** a Phase 1 dependency; green-field against
  this baseline only after owner written approval

## 4. Explicit non-goals (do not pull into Phase 1)

Complete RBAC, Redis revoke, enterprise Session/Workspace isolation, Skill/MCP
auto-assembly, Octop invoke, cost aggregation, ExpertBundle market, automated
eval gates — all later stages per baseline V1.2.
