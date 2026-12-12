# Contributing to agentscope-extensions

This repository uses **trunk-based development**. Short-lived branches merge
to `main` through pull requests. `main` is the only long-lived branch.

## Branch names

Format: `<type>/<short-description>` in lowercase, hyphen-separated.

| Prefix | Use |
| --- | --- |
| `feature/` | New capability |
| `fix/` | Defect |
| `hotfix/` | Production emergency |
| `release/` | Release preparation |
| `docs/` | Documentation only |
| `chore/` | CI, dependencies, repository maintenance |

Rules:

- Create branches from current `main`.
- Delete the branch after it merges.
- Do **not** use `smc-` or any personal / org-affiliation prefix.
- Do **not** put the repository name in the branch (`feature/agentscope-…`).
- Cursor cloud default names (`cursor/<description>-<suffix>`) must be
  renamed to a type prefix before opening the PR, unless the task already
  named a type-prefixed branch.

This repository does not use `develop`.

## Commits and PR titles

Use [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<scope>): <description>
```

Allowed types: `feat`, `fix`, `docs`, `ci`, `refactor`, `test`, `chore`,
`perf`, `style`, `build`, `revert`. Description starts with a lowercase
letter.

Examples:

- `chore(repo): initialize python package skeleton`
- `docs(adr): record v2.0.13 production candidate`

## Pull requests

Every PR must include:

1. **Requirement IDs** (for example `REP-01`, `P0-01`).
2. **Scope** — what landed and what is explicitly out of scope.
3. **Test evidence** — commands run and results.
4. **Risks** — including anything left `BLOCKED` or unverified.

Process:

- At least one non-author review.
- Identity, authorization, Workspace, MCP, and release changes need two
  approvals, one of them a maintainer.
- CI on the PR must pass.
- Keep PRs atomic. Do not mix repository init with business features.
- Do not merge unreviewed large AI-generated diffs.
- Short-lived branches: squash is acceptable. `release/` and `hotfix/`
  prefer a merge commit.

Do not push directly to `main`. Do not force-push `main`.

## Local checks

```bash
python -m pip install -e ".[dev]"
ruff check packages/python/src tests
ruff format packages/python/src tests
python -m pytest tests/unit
pre-commit run --all-files
```

Type checking is **not adopted** in the skeleton. Revisit when adapter code
lands. Secret scanning uses GitHub Secret Scanning plus
`detect-private-key` in pre-commit.

## Compatibility

Declare and test against the production candidate AgentScope version
(`v2.0.13`). Passing tests on `2.0.14dev` does not count as production
validation.

Import only public AgentScope APIs. Private modules (`_` prefix) need a
recorded exception.

## What not to do here

- Do not patch AgentScope core in this repo.
- Do not copy native Agent, Skill, MCP, Workspace, or Langfuse UIs.
- Do not invent replacements for unlocated historical adapters.
- Do not commit production secrets.
