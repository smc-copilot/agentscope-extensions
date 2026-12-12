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

### Added

- Repository engineering skeleton (REP-01–REP-09 / P0-01): installable
  `agentscope-extensions` package, pytest layout, Ruff and pre-commit,
  pull-request CI, changelog, contributing rules, and `docs/adr/`.
- Declared AgentScope production candidate: official tag `v2.0.13`
  (`2a736ad65c8be91f59717bb6093af0d8f7633a98`). `2.0.14dev` is tracking only.

### Notes

- No business modules yet. Existing adapter source is not located; see
  `docs/phase-0/existing-adapter-location.md`.

## Versioning policy

| Object | Policy |
| --- | --- |
| This Python package | SemVer / PEP 440, independent sequence (`0.1.0`, …) |
| AgentScope upstream | Keep upstream `vX.Y.Z` / `.postN` |
| Fork internal release (if needed) | Tag example `v2.0.13-1`; not a PyPI version string |
| Console (Phase 3) | Own version or repo Release tag |
| Compatibility matrix | Each extension release lists verified AgentScope versions |
