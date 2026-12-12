# Phase 1 acceptance input (FR-00-09)

- Date: 2026-12-12
- Extension `main` at closeout base: `ceddf68` (plus this V1.1 deliverables PR)
- Product goal: **enterprise Expert management**, not identity product

## Implementation matrix vs current code

| Capability | Owner | Status on main |
| --- | --- | --- |
| Expert list / search | Extension | Done |
| Taxonomy CRUD | Extension | Done |
| Create agent / bind existing | Extension + AgentScope HTTP | Done (unit MockTransport) |
| Soft-delete / archive | Extension | Done |
| Binding health | Extension | Done on detail |
| Debug URL `/chat/{agent_id}` | Extension + native UI route | Done |
| OpenAPI Expert API | Extension | Done (`expert-api-v1.yaml`) |
| Console CRUD alignment | Extension | Done (edit/archive included) |
| Expert authz roles | Extension | Done |
| Casdoor login / JWT authenticity | AgentScope native / gateway | **Not in AgentScope source** — env verify pending |
| Consume trusted principal | Extension | Done (`forwarded` / `mock`) |
| Console CI job | Extension workflow | Gap filled in this closeout (or proposed if workflow push blocked) |
| Live AgentScope + Casdoor E2E | Deploy | Open |

## Trusted identity boundary (for acceptance)

- Pass: Extension rejects missing proof / wrong roles / spoofed `X-User-ID`.
- Not required for Extension product acceptance: re-building Casdoor OIDC.
- Required for **full environment** acceptance: deploy owner documents how
  Casdoor (or equivalent) result is forwarded into `X-AS-*`.

## Expert CRUD transaction / consistency

- SQLite `ConnectionGuard` serializes access; create/update use transactions.
- Orphan Agent cleanup on persist failure.
- Soft-delete sets `status=archived` + `deleted_at`.

## Real联调 checklist (L5)

1. AgentScope at chosen pin reachable privately.
2. Forwarder sets `X-AS-Identity-Proof` + subject/roles.
3. `ASEXT_AUTH_MODE=forwarded` on Extension.
4. Create/bind/list/archive Expert against live Agent API.
5. Open `debug_url` as authorized developer only.
6. Confirm ordinary employee cannot hit Expert API or native manage UI.

## Explicit non-goals (do not expand Phase 1)

- Bundle / release / evaluation (open PR #2)
- Redis auth epoch / full enterprise RBAC
- Skill/MCP assembly, Octop, cost metering
- Patching AgentScope core
