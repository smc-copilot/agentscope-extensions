# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/)
(PEP 440 compatible).

The Python package version is independent of AgentScope. Each released
extension version must record the **verified** AgentScope tag and commit.

Production deploys pin exact tags/commits and lock files. Do not deploy from
floating `main` or `latest`.

## [Unreleased]

### Fixed

- Secret scanning rejects credential userinfo and query parameters in URLs.
- Install saga idempotency keys are scoped to expert, version, and bundle hash.
- Published and deprecated bundles cannot be re-signed or re-evaluated.
- Evaluation evidence stays bound to the hash that was actually evaluated.
- Skill/SOP locks fail closed when the catalog has no sha256.
- AgentScope catalog rows are checked for missing and revoked runtimes.
- Import validates the raw YAML mapping before parse coercion.
- Evaluation adapters require an explicit boolean `passed` flag.
- Bundle archives cap member count and payload size.
- URL credential scans percent-decode userinfo before deciding.
- Package validation always checks the parsed bundle artifact, not a
  caller-owned source mapping.
- `build` schema-validates the raw mapping before parse, matching import.
- URL password detection applies to every scheme (`postgres://`,
  `redis://`, `ssh://`, `git+https://`); username-only URLs are allowed.
- Nested credential URLs in path or query values are rejected, including
  glued hosts, protocol-relative `//user:pass@`, and repeatedly encoded
  forms, without a fail-open recursion cap.
- Query parameter names are matched with the same secret-key pattern as
  manifest keys; file bodies are scanned for scheme-relative URLs;
  over-encoded values fail closed.

### Added

- Expert asset management (P2-A/B/C/D, plan §8): ExpertBundle schema,
  YAML import/export, Ed25519 signing, secret rejection, dependency
  locking, release approval and audit, install saga (retry/compensation),
  rollback of configuration and dependency refs, evaluation gate with
  evidence bound to the released version. In-memory backends only.
- `packages/contracts/json-schema/expert-bundle-v1.json`.
- Package version `0.2.0`.

### Notes

- Historical adapter source is still not located; Phase 2 is a new
  implementation (ADR 0002).
- DeepEval, Promptfoo, Langfuse, WeKnora, PostgreSQL, and object storage
  were not executed.

## [0.1.0]

### Added

- Repository engineering skeleton (REP-01–REP-09 / P0-01): installable
  `agentscope-extensions` package, pytest layout, Ruff and pre-commit,
  pull-request CI, changelog, contributing rules, and `docs/adr/`.
- Declared AgentScope production candidate: official tag `v2.0.13`
  (`2a736ad65c8be91f59717bb6093af0d8f7633a98`). `2.0.14dev` is tracking only.

## Versioning policy

| Object | Policy |
| --- | --- |
| This Python package | SemVer / PEP 440, independent sequence (`0.1.0`, …) |
| AgentScope upstream | Keep upstream `vX.Y.Z` / `.postN` |
| Fork internal release (if needed) | Tag example `v2.0.13-1`; not a PyPI version string |
| Console (Phase 3) | Own version or repo Release tag |
| Compatibility matrix | Each extension release lists verified AgentScope versions |
