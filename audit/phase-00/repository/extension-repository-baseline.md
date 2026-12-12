# Extension repository baseline (P00-01)

- Date: 2026-12-12
- Audited working tree: `d:\git\agents-platform\agentscope-extensions`

## 1. Git facts

| Item | Value |
| --- | --- |
| Remote `origin` | `git@github.com:smc-copilot/agentscope-extensions.git` |
| Engineering baseline branch | `chore/repository-init` |
| Engineering baseline HEAD | `8578597944098191193e0d413ad6abe8e3e15956` |
| Baseline subject | `chore(repo): initialize python package skeleton` |
| This audit branch | `docs/phase-00-audit` (based on the baseline above) |
| Relative baseline → `main` | 1 ahead, 0 behind |
| Remote branches | `main`, `chore/repository-init`, `feature/expert-management` |
| Tags / releases | 0 |
| Package name / version on baseline | `agentscope-extensions` / `0.1.0` |

PRD-00 §4.1 records the Extension repository as empty on 2026-12-12. That is no
longer accurate for the remote: `main` is still bootstrap-only, while
`chore/repository-init` already carries the FR-00-01 skeleton (PR #1). This
audit **reuses that branch** and does not re-initialise. The stacked
`feature/expert-management` product code is referenced where needed but is
**not** the Phase 0 engineering baseline.

## 2. Actual layout on the engineering baseline (`8578597`)

```text
agentscope-extensions/          # chore/repository-init
├── .github/workflows/ci.yml
├── docs/adr/
├── docs/phase-0/existing-adapter-location.md
├── packages/python/src/agentscope_extensions/
│   ├── __init__.py             # version + AgentScope pin constants
│   └── py.typed
├── tests/unit/test_package_metadata.py
├── pyproject.toml              # 0.1.0, optional agentscope==2.0.13
└── README.md | CONTRIBUTING.md | CHANGELOG.md | LICENSE
```

This audit adds only `audit/phase-00/`.

Stacked product branch `feature/expert-management` (not in this baseline)
additionally carries `bundle/`, `release/`, `evaluation/`, `expert.py`,
`packages/contracts/`, and 26 unit tests — see handoff / PR #2.

## 3. Deviation from the PRD-00 §7 target structure

| PRD-00 target | Actual | Action |
| --- | --- | --- |
| `packages/python/agentscope_extensions/` | `packages/python/src/agentscope_extensions/` | Keep. `src` layout is already wired through `pyproject.toml` `package-dir`; moving it is a no-value refactor forbidden by FR-00-06. |
| `tests/unit/` + `tests/contract/` | `tests/unit/` only | Keep for now. The schema contract test lives in `tests/unit/test_schema_contract.py`. Split when a real OpenAPI contract exists (Phase 1). |
| `contracts/openapi/` + `contracts/json-schema/` | `packages/contracts/json-schema/` + `examples/` | Keep path. No OpenAPI document exists because the package exposes no HTTP surface yet. |
| `docs/architecture/`, `docs/adr/`, `docs/development/` | `docs/adr/`, `docs/phase-0/`, `docs/phase-2/` | Keep. Creating empty `architecture/` and `development/` directories is forbidden by FR-00-01. |
| `audit/phase-00/` | **created by this audit** | Done. |

**Verdict: PASS.** FR-00-01 acceptance (installable, lintable, testable,
traceable initial commit, README stating repository duty and core
non-invasion) is met. Evidence is in
`../engineering/extension-build-baseline.md`.

## 4. Scope note on the existing product code

The code on `feature/expert-management` implements ExpertBundle, release
lifecycle and evaluation gating. Its internal documents call this "Phase 2",
which refers to the **older development plan V1.0** numbering, not stage 2 of
the current stage baseline V1.2 (identity, authorisation, isolation). The two
numbering schemes must not be conflated when judging stage progress.

That code is **not** Phase 0 scope and is **not** validated by this audit. It
remains unmerged and unreviewed. See `../engineering/branch-and-pr-rules.md`.
