# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/)
(PEP 440 compatible).

## [0.7.0] - 2026-12-13

### Added

- Phase 3 PR-B resource assembly: resource plans (draft/validate/activate),
  session assembly, MCP proxy (`/internal/mcp`), SQLite schema **v7**.
- `resources` package: `PlanService`, `AssemblyService`, assembly hook for
  `InvocationService`, admin `/api/v1/experts/{id}/resources` routes.
- Expert Console **运行资源** page (`/experts/:id/resources`).
- Unit tests for plans, assembly concurrency, MCP proxy grants; fakes for
  WeKnora/MCP upstream.
- `deliverables/phase-03/` documentation pack.

### Changed

- `InvocationService` accepts `READY` and `DEGRADED` assembly; `ASSEMBLY_FAILED`
  on required resource failure.
- Package version **0.7.0**.

## [0.6.0] - 2026-12-13

### Added

- Phase 2 PR-A runtime invocation: `InvocationService`, `/api/v1/invocations`,
  session messages, SQLite schema **v6** `invocation` table.
- `AgentScopeClient` session/chat/result/interrupt and workspace skill/MCP methods.
- `resolve_native_user_id` identity mapping helper (server-side only).
- Unit tests with mocked AgentScope; `scripts/runtime_invocation_client.py`.

### Changed

- `SessionBindingService.create_binding` optionally provisions native sessions
  (`runtime_ref`).
- Package version **0.6.0**.

## [0.5.1] - 2026-12-12

### Added

- PRD-02 V1.1 dual identity chains: `ActorContext` admin vs runtime,
  `X-AS-Actor-Context`, audit `actor_context`, schema **v5**.
- Admin-only grant/approve/session-revoke gates; runtime-only authz check and
  session bind/continue.
- Console forces Admin Actor header; rejects runtime-only login tokens.
- V1.1 deliverables refresh, G-02-01～09 remap, WP-02-H baseline change request.

### Changed

- Package version 0.5.1; formal gates follow PRD-02 V1.1 / baseline V1.4.

## [0.5.0] - 2026-12-12

### Added

- Phase 2 authorization: grants, revoke barriers, subscription requests and
  approvals, catalog and `authz` decision routes.
- Auth epoch (`auth_subject_version` / `auth_expert_version`) with optional
  Redis mirror for multi-instance coherence.
- Session and workspace bindings with continuous authorization checks.
- SQLite schema **v4** authz tables (`authz/schema.sql`); enterprise PostgreSQL
  DDL (`storage/postgresql_schema.sql`).
- OpenAPI `authorization-api-v1.yaml`; Expert Console catalog, subscriptions,
  and authorizations pages.
- Isolated Phase 2 remote harness (`scripts/phase02_remote_*.py`,
  `tests/integration/phase02/`).

### Changed

- Package version 0.5.0; formal acceptance gated on G-02-01 through G-02-06
  (see `deliverables/phase-02/`).

### Notes

- Revoke SLA (100 rounds) passed on synthetic principals at 192.168.99.69
  isolated stack; PER_SESSION `runsc` isolation remains BLOCKED.
- WP-02-H Hindsight deferred (superseded by V1.1 baseline-change path in 0.5.1).

## [0.4.0] - 2026-12-12

### Added

- Binding health tri-state (`HEALTHY` / `UNHEALTHY` / `UNKNOWN`).
- Gateway-aware AgentScope adapter (`gateway_service_account`: Basic, Origin,
  TLS verify flag, JSON Accept); record-id-only binding.
- Taxonomy delete returns 409 when referenced; folder name unique per category
  (schema v3); invalid taxonomy refs return 400; `orphan_agents` table.
- `ASEXT_ENV` production guard; URL-encoded debug paths.
- Archived listing/detail via `include_archived`; idempotent archive.

### Changed

- Soft-delete never removes the native AgentScope Agent.
- Upstream AgentScope faults map to 502/504 with `error_code`.

## [0.3.2] - 2026-12-12

### Added

- PRD-00 V1.1 Stage 0 closeout under `deliverables/phase-00/`.
- OpenAPI check script (`scripts/check_openapi.py`); Console+OpenAPI CI proposed
  in `docs/phase-1/ci-workflow.proposed.yml` (workflow file push needs
  `workflow` OAuth scope).
- `audit/phase-00/SUPERSEDED.md` pointing V1.0 adapter/Casdoor-in-Extension
  gates to the V1.1 pack.

## [0.3.1] - 2026-12-12

### Changed

- Identity boundary: Extension consumes AgentScope-forwarded or mock principal;
  does not re-implement Casdoor OIDC/JWKS. Soft-delete archives experts;
  native debug URL defaults to `/chat/{agent_id}`. Orphan Agent cleanup on
  Expert persist failure. Console detail supports edit/archive.

### Added

- `docs/phase-1/identity-boundary.md` and `GET /api/v1/auth/identity-contract`.

## [0.3.0] - 2026-12-12

### Added

- Phase 1 Expert management API: mock/forwarded identity consumption, SQLite
  Expert and taxonomy stores, AgentScope HTTP adapter, FastAPI `/api/v1`.
- Expert Console (`packages/console`): list/search, create/bind, detail with
  binding health and native debug jump, taxonomy management.
- OpenAPI contract `packages/contracts/openapi/expert-api-v1.yaml`.
- Phase 1 runbook `docs/phase-1/expert-console.md`.

### Notes

- Does not include Bundle/release/evaluation from the separate
  `feature/expert-management` branch.
- Redis auth epoch and full RBAC remain Phase 2.
  Casdoor authenticity remains AgentScope native identity.

## [0.1.0] - 2026-12-12

### Added

- Repository engineering skeleton: installable package, pytest, Ruff,
  pre-commit, PR CI, changelog, contributing rules, and `docs/adr/`.
- Declared AgentScope production candidate: official tag `v2.0.13`.
