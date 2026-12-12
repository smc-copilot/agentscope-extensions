# Requirement scope — Phase 02 (PRD-02 V1.0)

## In scope (delivered in 0.5.0)

- **Authorization store**: grants, revoke barriers, subscription requests, approvals, audit rows (SQLite default; PostgreSQL DDL provided).
- **Decision service**: `ALLOW` / `DENY` / `REVOKED` / `EXPIRED` / `NOT_FOUND` / `INDETERMINATE`; fail-closed on indeterminate epoch when Redis is required.
- **API**: catalog, grants CRUD, subscription workflow, `authz/check`, session bindings (`authorization-api-v1.yaml`).
- **Auth epoch**: per-subject and per-expert version bumps on grant/revoke; optional Redis mirror for multi-instance coherence.
- **Console**: employee-facing catalog; manager flows for subscriptions and grant visibility (mock JWT in dev).
- **Tests**: unit coverage for decision, service, routes, session binding, OpenAPI contract; integration revoke-SLA harness (optional env).

## Out of scope / deferred

- **WP-02-H Hindsight** — not integrated; no claim of pass.
- **Casdoor OIDC/JWKS inside Extension** — identity remains upstream; Extension consumes forwarded or mock principal only.
- **Full org directory sync** — blocked on G-02-06; use `employee_identity`, `department`, `role_binding` fixtures.
- **Production runsc/gVisor sandbox** — workspace `runtime_ref` is structural only until runtime is available.
- **Octop employee invocation (stage 4A)** — unchanged from Phase 01 handover.

## Acceptance gates (formal)

| Gate | Requirement | Phase 02 status |
| --- | --- | --- |
| G-02-01 | Live Casdoor forwarder + header hygiene | BLOCKED |
| G-02-02 | ≥2 distinct employee principals at ingress | BLOCKED |
| G-02-03 | Non-admin native UI denial proof | BLOCKED |
| G-02-04 | `.github/workflows` CI applied and green | BLOCKED |
| G-02-05 | Approved gateway forwards `X-AS-*` + proof | BLOCKED (design + tests) |
| G-02-06 | Confirmed org/dept source of truth | BLOCKED |

Engineering evidence (synthetic identity, isolated Docker harness) supports **PASS_WITH_LIMITATIONS** for implementation quality, not formal gate closure.