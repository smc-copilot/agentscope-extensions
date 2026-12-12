# ADR 0001: Independent extension repository, trunk-based workflow, AgentScope v2.0.13 pin

- Status: Accepted
- Date: 2026-12-12
- Requirement IDs: REP-01–REP-09, P0-01

## Context

Enterprise AgentScope work must not live in the core fork. The development
plan V1.0 names `smc-copilot/agentscope-extensions` as the unique extension
home. The fork `main` currently tracks upstream `2.0.14dev`; the latest
official tag is `v2.0.13`.

## Decision

1. Keep all enterprise backend (and later Console) source in this
   repository. Do not add business modules to `smc-copilot/agentscope`.
2. Use trunk-based development: short-lived `feature/*`, `fix/*`,
   `hotfix/*`, `release/*`, `docs/*`, `chore/*` branches merge to `main`
   through PRs. No `smc-` or personal prefixes. No `develop` branch.
3. Pin the production candidate core to upstream tag **v2.0.13**
   (commit `2a736ad65c8be91f59717bb6093af0d8f7633a98`) via extra
   `agentscope==2.0.13`. Treat `2.0.14dev` as evaluation-only.
4. Ship an installable Python package under `packages/python` first.
   Do not pre-create empty business directories or substitute adapters.
5. Use Ruff + pre-commit + pytest + PR CI as the initial quality gate.
   Type checking is not adopted in the skeleton.

## Consequences

- Phase 1 features wait for Phase 0 (adapter location, test provenance,
  native API matrix).
- Compatibility CI against two AgentScope versions is deferred until
  there is adapter code to exercise.
- Branch protection (REP-10) remains an administrator action outside Git.
