# Branch and PR rules (P00-02)

- Date: 2026-12-12
- Status: **documented recommendation**; protection not claimed as enabled

## 1. Branch naming (already in use)

Short-lived branches merge to `main` via PR:

- `feature/*` · `fix/*` · `hotfix/*` · `release/*` · `docs/*` · `chore/*`

Do **not** use `smc-` or personal prefixes. No long-lived `develop` branch.

Current examples that already follow the rule:

| Branch | Role |
| --- | --- |
| `chore/repository-init` | FR-00-01 skeleton (PR #1) — **Phase 0 engineering baseline** |
| `feature/expert-management` | Expert asset governance (PR #2), stacked on #1 |
| `docs/phase-00-audit` | This audit delivery (based on `chore/repository-init`) |

## 2. Review policy

| Change type | Minimum |
| --- | --- |
| Ordinary | 1 non-author review |
| Identity, authorisation, Workspace, MCP, release/signing | 2 approvals, including 1 maintainer |

## 3. Merge order for the existing stack

```text
main ← PR #1 (chore/repository-init) ← PR #2 (feature/expert-management)
```

Do **not** merge #2 onto `main` while its GitHub base remains
`chore/repository-init`. After #1 lands, retarget #2 to `main` or merge the
stack in order.

## 4. This audit branch

- Base: `origin/chore/repository-init` @ `8578597`
- Contents: `audit/phase-00/**` only
- Intent: document Phase 0 evidence without carrying the unreviewed
  expert-management product diff
