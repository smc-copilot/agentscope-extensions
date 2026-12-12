# AgentScope version matrix (FR-00-03)

- Date: 2026-12-12

## Baselines

| Role | Ref | Commit | Version | Evidence |
| --- | --- | --- | --- | --- |
| Upstream tracking / static audit | fork `main` | `64e1ac65338a71e6f115461d03938d3eca522dbf` | `2.0.14dev` | local `src/agentscope/_version.py` |
| Extension HTTP adapter design target | same tree for route/schema audit | `64e1ac65…` | `2.0.14dev` | Agent router source |
| Production candidate | upstream tag `v2.0.13` | `2a736ad65c8be91f59717bb6093af0d8f7633a98` | `2.0.13` | ADR 0001 + `pyproject.toml` optional extra |

Do **not** collapse production candidate and tracking HEAD.

## Extension declaration

```toml
[project.optional-dependencies]
agentscope = ["agentscope==2.0.13"]
```

Runtime Phase 1 uses **HTTP** (`AgentScopeClient`), not in-process import.
Optional extra is for embedding only.

## Gaps

| Item | Status |
| --- | --- |
| Fork HEAD + version file | Verified |
| Local core patches in fork | None observed in prior fork baseline |
| Official `v2.0.13` re-fetch / tree SHA | Carried from documented pin; re-verify when network remote available |
| ahead/behind vs upstream `main` | **BLOCKED** without `upstream` remote on this machine |
| Live two-version compatibility CI | Deferred (not required to close Phase 0 docs) |
