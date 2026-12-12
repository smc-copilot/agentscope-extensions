# AgentScope version matrix (P00-07)

- Date: 2026-12-12
- Precision requirement: every row pinned to a commit (PRD-00 FR-00-07)

## 1. Baselines

| Role | Ref | Commit | Version string | Source of truth |
| --- | --- | --- | --- | --- |
| Upstream tracking baseline | fork `main` | `64e1ac65338a71e6f115461d03938d3eca522dbf` | `2.0.14dev` | local `git` + `src/agentscope/_version.py` (verified today) |
| Extension integration-test baseline | fork `main` | `64e1ac65338a71e6f115461d03938d3eca522dbf` | `2.0.14dev` | same |
| Production candidate baseline | upstream tag `v2.0.13` | `2a736ad65c8be91f59717bb6093af0d8f7633a98` | `2.0.13` | stage baseline V1.2 §4 and ADR 0001; **not re-verified today** (no network) |

Decision for this stage: the **static audit baseline is `64e1ac65`**, because
that is the only tree available locally. The production candidate stays
`v2.0.13` per ADR 0001. These are deliberately different; do not collapse them.

## 2. Declared dependency in the Extension package

`pyproject.toml`:

```toml
[project.optional-dependencies]
agentscope = ["agentscope==2.0.13"]
```

The core is an **optional extra**, not a base dependency. `agentscope` is not
imported anywhere in `packages/python/src/agentscope_extensions`, so the current
package installs and tests without the core present. That is why the L1 run in
`../engineering/extension-build-baseline.md` is valid without AgentScope.

Consequence: the pinned `2.0.13` is a declaration, not an exercised contract.
No code path today proves compatibility with either `2.0.13` or `2.0.14dev`.

## 3. Gaps against FR-00-07

| Required | Status |
| --- | --- |
| Fork HEAD, version file | Verified |
| Fork local tags / releases | Verified: none |
| Official `v2.0.13` tag commit | **Carried over from the 2026-12-12 GitHub snapshot; not re-verified** |
| ahead / behind vs upstream `main` | **BLOCKED**: no `upstream` remote, no network |
| merge-base and Tree SHA vs upstream | **BLOCKED**: same reason |
| Local core patches | None found (see `agentscope-fork-baseline.md` §2) |
| Agent CRUD / Schema contract test against the chosen baseline | **BLOCKED**: requires a running instance; see `../native-api/compatibility-test-report.md` |

## 4. Recommendation

1. Add an `upstream` remote (`agentscope-ai/agentscope`) on a machine with
   network access and record `merge-base`, ahead/behind, and the `v2.0.13` tree
   SHA. This is a one-command read-only step and closes the two BLOCKED rows.
2. Do not move the production candidate off `v2.0.13` in this stage. PRD-00
   FR-00-07 explicitly does not require a production upgrade decision now.
3. When Phase 1 adapter code lands, pin the test matrix to **both**
   `2.0.13` (production candidate) and `64e1ac65` (tracking), and only then
   enable the two-version compatibility CI deferred by ADR 0001.
