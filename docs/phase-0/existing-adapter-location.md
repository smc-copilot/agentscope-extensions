# Phase 0: existing adapter location (P0-02)

- Date: 2026-12-12
- Status: **BLOCKED / not located**
- Scope: read-only GitHub lookup during repository initialization
- Not a claim that historical assets were audited or migrated

V1.1 described 43 modules and 1029 tests already complete. Those numbers
remain unverified. This note records what the init pass could and could
not see. It does **not** regenerate adapters from module names.

## Searches performed

| Target | Method | Result |
| --- | --- | --- |
| `smc-copilot/agentscope-extensions` | GitHub repo + git | Empty of product code. Only the bootstrap `main` README commit existed before this PR. |
| `smc-copilot/agentscope` | Contents of `src/agentscope` on `main`; architecture report 2026-12-12 | Clean upstream Python AgentScope tree. No enterprise extension package. HEAD `64e1ac65338a71e6f115461d03938d3eca522dbf` reported identical to upstream `main`. Version file `2.0.14dev`. |
| Code search `org/user:smc-copilot` for `agentscope_extensions`, `ExpertBundle`, `1029` | GitHub code search | Zero hits. Several queries returned `incomplete_results: true` with empty `items`, so search is not a complete index proof. |
| Accessible GitHub repos for accounts `smc-copilot` and `loudon84` | `list_my_repositories` | Listed; no repository named as an AgentScope enterprise adapter home besides this empty extensions repo. |
| `agentscope-deployment` | Repository search `user:smc-copilot` | Not found. |

## Related repositories (not the missing adapter)

These exist and were inspected at directory / README level. They are **not**
accepted as the V1.1 AgentScope enterprise adapter source.

| Repository | What it is | Why it is not the missing adapter |
| --- | --- | --- |
| [smc-copilot/octop-docker-runtime-adapter](https://github.com/smc-copilot/octop-docker-runtime-adapter) | Octop Docker sandbox adapter (per-user shared container, `sitecustomize.py`). Tests: `tests/test_contract_and_ops.py`, `test_user_runtime.py`, `test_workspace_batch.py` (four files, not 1029). | Targets Octop 1.0.3b7 Docker runtime, not AgentScope public APIs. |
| [smc-copilot/octop-router](https://github.com/smc-copilot/octop-router) | HTTP/nginx router for Octop | Routing, not AgentScope adapters. |
| [smc-copilot/octop](https://github.com/smc-copilot/octop) | Fork of TencentCloud/Octop | Product fork, not the extension package. |
| [smc-copilot/skillhub](https://github.com/smc-copilot/skillhub) | Fork of an enterprise skill registry | Out of Phase 0/1 freeze until located adapters exist. |
| [smc-copilot/casdoor](https://github.com/smc-copilot/casdoor) | IAM fork | Identity product, not the AgentScope adapter layer. |
| [smc-copilot/WeKnora](https://github.com/smc-copilot/WeKnora) | Knowledge platform fork | External system, not the adapter. |
| [smc-copilot/governance-engineering](https://github.com/smc-copilot/governance-engineering) | Governance engineering package | Unrelated GES/skills tree. |

## Unverified V1.1 claims

| Claim | Status |
| --- | --- |
| 43 modules exist and map to plan §4 | **Unlocated** |
| 1029 tests exist and have been executed | **Unlocated** |
| P0–P3 already implemented | **Unlocated** |

## Second search (2026-12-12, expert-management work)

Repeated before implementing Phase 2, per plan §6.3. Still **not located**.

| Target | Method | Result |
| --- | --- | --- |
| `user/org:smc-copilot` `ExpertBundle`, `expert_bundle`, `agentscope_extensions` | GitHub code search | `total_count: 0`, some queries `incomplete_results: true` |
| `smc-copilot/agentscope` branches | `list_branches` | Only `main` (`64e1ac6533`). No extension package. |
| `user:smc-copilot fork:true` repositories | Repository search | 19 repos. Forks include `agentscope`, `octop`, `skillhub`, `casdoor`, `WeKnora`, `nocobase`, `skyvern`, `hermes-registry`, `mayfly-go`. None is an AgentScope ExpertBundle tree. |
| `loudon84/*` (`dgo-hub`, `agent-teams`) | Code search for ExpertBundle | Zero hits; not treated as the missing adapter. |
| `agentscope-deployment` | Repo lookup | Not found. |

Related trees (`octop`, `skillhub`, `octop-docker-runtime-adapter`) were inspected at tree/README level again and are still **not** the V1.1 enterprise adapter.

## Follow-up

1. Historical adapter source, 43-module map, and 1029 tests remain **unlocated**.
2. The project owner authorized implementing expert-management (plan §8)
   in this repository without waiting for that source. That implementation
   is a new codebase; it is not a migration (ADR 0002).
3. Phase 0 stays `PARTIAL` for historical-asset audit. Phase 1 identity /
   isolation / invocation is still not started. Phase 3 Console is not
   started.
