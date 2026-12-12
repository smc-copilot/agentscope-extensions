# CI baseline (P00-01 / P00-02)

- Date: 2026-12-12
- File: `.github/workflows/ci.yml` (present on `chore/repository-init`)

## 1. What CI runs

| Trigger | Jobs |
| --- | --- |
| `pull_request` | `lint, test, build` on Python 3.11 and 3.12 |
| `push` to `main` | same |

Steps: checkout → setup-python → `pip install -e ".[dev]"` → `ruff check` →
`ruff format --check` → `pytest tests/unit` → `python -m build`.

Permissions: `contents: read`. Timeout: 15 minutes. `fail-fast: false`.

## 2. What CI does **not** run (correct for Phase 0)

- Casdoor / Redis / PostgreSQL / OpenSandbox / Octop / NEW-API online deps
- AgentScope live HTTP contract tests
- Secret scanning (not configured in this workflow)

## 3. Required-check recommendation

Administrator should mark both matrix legs as required status checks before
merging to `main`. Until then, CI success on a PR is observed locally /
historically but **not** enforced by branch protection
(`../repository/github-governance-gap.md`).
