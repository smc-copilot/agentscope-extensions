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

## Follow-up (not this PR)

1. Obtain the source repository / branch / commit from the project owner.
2. Re-run module mapping and execute tests from that commit (P0-03, P0-04).
3. Until then, Phase 0 remains `PARTIAL / BLOCKED`. Phase 1 must not start
   on invented replacements.
