# Adapter repository identity (P00-03)

- Date: 2026-12-12
- Requirement: PRD-00 FR-00-03
- Verdict: **NOT_FOUND (closed for this stage)**

## 1. Definition used by this audit

In PRD-00 §1, "AgentScope Adapter" means the **enterprise extension layer** that
calls AgentScope native APIs (identity, Session, Workspace, Skill/MCP, Agent
CRUD, and so on). It is not AgentScope core source, and it is not an Octop
runtime adapter.

The historical claim under audit is:

> adapter P0–P3 already complete, 43 modules, 1029 offline unit tests

That claim is treated as a **historical declaration**, not as a fact
(PRD-00 §4.2).

## 2. Search scope (facts)

| Target | Method | Result |
| --- | --- | --- |
| `d:\git\agents-platform\agentscope` @ `64e1ac65` | whole-tree marker search | No enterprise adapter package. See `../repository/agentscope-fork-baseline.md`. |
| `d:\git\agents-platform\agentscope-extensions` @ `8578597` (`chore/repository-init`) | tree listing | Skeleton only: 1 package `__init__.py`, 1 metadata test. No P0–P3 modules. |
| Same repo @ `1e7addd` (`feature/expert-management`) | tree listing | New ExpertBundle / release / evaluation library (32 `.py`, 26 tests). Self-described as **new implementation, not a migration** (ADR 0002). |
| Prior GitHub searches recorded in-repo | `docs/phase-0/existing-adapter-location.md` | Twice marked unlocated; related Octop/Casdoor/SkillHub/WeKnora repos excluded. |

No third adapter repository exists inside this workspace. Per project owner
direction on 2026-12-12, local AgentScope + Extension trees are the only
authoritative sources for this stage; external disk-wide hunting is out of
scope.

## 3. Identity record

| Field | Value |
| --- | --- |
| Repository full name | **not located** |
| Default / current branch | n/a |
| HEAD commit | n/a |
| Git Tree SHA | n/a |
| Directory / tech stack | n/a |
| Entry / dependency files | n/a |
| Test directory / runner | n/a |

## 4. Closure decision required from the project owner

PRD-00 §9.1 and §11: while the historical adapter is unlocated, P00-03–P00-06
must not be marked PASS, and the stage must not be claimed fully complete
unless the owner either:

1. supplies a recoverable source path or package; or
2. **writes** that the historical source is unrecoverable / audit-failed and
   formally revises the stage baseline to allow green-field work on already
   confirmed API contracts.

This audit closes the search against the two local repositories as
**NOT_FOUND**. It does **not** by itself authorise Phase 1 development.

## 5. What is *not* the missing adapter

| Tree | Why it is not the historical adapter |
| --- | --- |
| `agentscope/` | Upstream core. Zero enterprise markers. |
| `agentscope-extensions` @ `chore/repository-init` | Phase 0 skeleton only. |
| `agentscope-extensions` @ `feature/expert-management` | New P2-A–D asset governance; 32 modules / 26 tests; ADR 0002 says not a migration. |
