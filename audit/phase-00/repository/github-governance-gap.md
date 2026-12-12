# GitHub governance gap (P00-02)

- Date: 2026-12-12
- Scope: reported only. PRD-00 §5 and §9.3 reserve every setting below to the
  repository administrator. **Nothing here was applied.**

## 1. Observed state

Local evidence only; no GitHub API call was made from this environment.

| Repository | Observation | Source |
| --- | --- | --- |
| `smc-copilot/agentscope-extensions` | 3 remote branches (`main`, `chore/repository-init`, `feature/expert-management`), 0 tags, 0 releases | local `git` refs |
| `smc-copilot/agentscope-extensions` | 1 workflow: `.github/workflows/ci.yml` | working tree |
| `smc-copilot/agentscope` | branch `main` only locally, 0 local tags, 14 inherited workflows | local `git` refs, working tree |

Branch protection, required checks, required reviewers, Actions enablement and
ruleset state are **not observable** from a local clone. The prior handoff
recorded both Extension PRs as `open`, CI `success`, and without a non-author
human approval. That is carried forward as a historical claim, not re-verified.

## 2. Gaps and recommended administrator actions

| ID | Gap | Recommendation | Owner |
| --- | --- | --- | --- |
| GOV-01 | `main` has no branch protection on either repository | Protect `main`: block force-push and deletion, require PR | repo admin |
| GOV-02 | No required status check | Require `lint, test, build (3.11)` and `(3.12)` on the Extension repository | repo admin |
| GOV-03 | No required reviewer | Require 1 non-author approval; 2 (one maintainer) for changes touching identity, authorisation, workspace, MCP or release | repo admin |
| GOV-04 | Two stacked PRs unmerged and unreviewed | Review `#1` first, then `#2` (base is `chore/repository-init`, not `main`). Do not merge `#2` alone | maintainers |
| GOV-05 | Fork inherits `publish-pypi.yml` | Decide whether to disable release-triggered PyPI publishing on the fork | repo admin |
| GOV-06 | Fork Actions enablement unknown | Confirm whether the 14 inherited workflows run on the fork, and whether that is wanted | repo admin |
| GOV-07 | No tag or release convention in use | Confirm the internal version format question still open in `agentscope-repository-rules.md` | team |
| GOV-08 | Secret scanning / push protection state unknown | Confirm enabled before any credential-adjacent code lands | repo admin |

## 3. Honesty constraint

Per PRD-00 FR-00-02, protection must not be described as enabled until an
administrator confirms it. As of this audit, for both repositories:

> Branch protection: **not verified as enabled**. Treat `main` as unprotected.
