# Extension repository baseline (FR-00-01)

- Captured: 2026-12-12
- Default branch: `main`
- HEAD: `ceddf68a9b0401bb129379c0bfcbc9840fcd3dfb`
- Package version: `0.3.1`

## PR / merge state

| PR | Title | State | Note |
| --- | --- | --- | --- |
| #1 | chore(repo): initialize python package skeleton | MERGED | base of stack |
| #5 | feat(expert): Phase 1 Expert Console and CRUD API | MERGED | Expert product on main |
| #4 | docs(audit): Phase 0 PRD-00 audit deliverables | MERGED | V1.0 audit tree under `audit/phase-00/` |
| #2 | feat(expert): add bundle, release, and evaluation governance | OPEN | Out of Phase 0 / Phase 1 Expert Console scope |

Tag/Release: none on Extension at closeout.

## Tree (product-relevant)

| Path | Role |
| --- | --- |
| `packages/python/` | Expert API, authz, AgentScope HTTP adapter, SQLite store |
| `packages/console/` | Expert Console (Vite + React) |
| `packages/contracts/openapi/expert-api-v1.yaml` | OpenAPI |
| `tests/unit/` | L1 unit tests |
| `.github/workflows/ci.yml` | PR/main CI |
| `docs/phase-1/` | Phase 1 runbook + identity boundary |
| `audit/phase-00/` | **V1.0** audit (partially superseded) |
| `deliverables/phase-00/` | **V1.1** closeout (this directory) |

## Completed vs incomplete

| Area | Status |
| --- | --- |
| Installable Python package | Done |
| Expert CRUD + taxonomy + soft-delete | Done on `main` |
| Console list/create/detail/edit/archive/taxonomy | Done on `main` |
| Identity: mock + forwarded consumption | Done |
| Casdoor OIDC in Extension | **Out of scope** (correctly absent) |
| Live AgentScope/Casdoor integration proof | Incomplete (env) |
| Historical Adapter migration | **N/A** under V1.1 |

Evidence: `evidence/source-manifests/extension-head.txt`, `extension-main-tree.txt`.
