# CI gap report (FR-00-02)

- Date: 2026-12-12
- Workflow: `.github/workflows/ci.yml`
- Prior proposal: `docs/phase-1/ci-workflow.proposed.yml`

## Current coverage (before this closeout)

| Check | Present? |
| --- | --- |
| Python install (`pip install -e ".[dev]"`) | Yes |
| Ruff check / format | Yes |
| pytest `tests/unit` | Yes |
| `python -m build` | Yes |
| Console `npm install` / lint / build | **No** (only in proposed file) |
| OpenAPI contract parse/presence | **No** |

Matrix: Python 3.11 + 3.12. Triggers: `pull_request`, `push` to `main`.

## Minimum gap fill (this closeout)

1. Add `console` job (Node 22) for `packages/console` lint + build.
2. Add OpenAPI presence/parse step on the Python job via
   `scripts/check_openapi.py` (no extra runtime dependency).

**Push limitation:** OAuth token for this closeout **lacks `workflow` scope**,
so `.github/workflows/ci.yml` was **not** updated on the remote. Full desired
workflow is in `docs/phase-1/ci-workflow.proposed.yml`. `scripts/check_openapi.py`
is in-repo and runnable locally / once the workflow is applied.

Admin action: grant `workflow` scope (or apply the proposed file manually), then
replace `.github/workflows/ci.yml`.

## Explicit non-goals for CI now

- Live Casdoor / AgentScope HTTP contract jobs
- Redis / PostgreSQL / OpenSandbox / Octop
- Claiming branch-protection required checks without admin apply

## Admin checklist

- [ ] Confirm Actions enabled on `smc-copilot/agentscope-extensions`
- [ ] Mark Python 3.11/3.12 + console jobs as required when branch protection exists
- [ ] Do not treat Mock JWT unit success as Casdoor integration proof
