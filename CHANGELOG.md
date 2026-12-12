# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/)
(PEP 440 compatible).

## [0.3.0] - 2026-12-12

### Added

- Phase 1 Expert management API: Mock/Casdoor JWT auth, SQLite Expert and
  taxonomy stores, AgentScope HTTP adapter, FastAPI routes under `/api/v1`.
- Expert Console (`packages/console`): list/search, create/bind, detail with
  binding health and native debug jump, taxonomy management.
- OpenAPI contract `packages/contracts/openapi/expert-api-v1.yaml`.
- Phase 1 runbook `docs/phase-1/expert-console.md`.

### Notes

- Does not include Bundle/release/evaluation from the separate
  `feature/expert-management` branch.
- Redis auth epoch and full RBAC remain Phase 2.

## [0.1.0] - 2026-12-12

### Added

- Repository engineering skeleton: installable package, pytest, Ruff,
  pre-commit, PR CI, changelog, contributing rules, and `docs/adr/`.
- Declared AgentScope production candidate: official tag `v2.0.13`.
