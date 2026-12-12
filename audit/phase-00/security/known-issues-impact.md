# Known native defect impact (P00-10)

- Date: 2026-12-12
- AgentScope commit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Constraint: audit and recommend only; **do not patch AgentScope core**

## Matrix

| ID | Claim | Verdict | Blocks Phase 1? | Extension mitigation |
| --- | --- | --- | --- | --- |
| KI-01 | OpenSandbox timeout reclaim leaves stale handles | **PRESENT** | No (Phase 1 is Expert CRUD / Console; sandbox is later) | On any renew/command failure, drop cache and re-resolve; do not treat non-404 as healthy; avoid `overwrite_file` without lease check |
| KI-02 | `ResourceAccessPolicyBase` full-list then Python filter | **PARTIAL** | No if DenyAll kept | Override `resolve_accessible` / `can_edit` with indexed IAM lookups; never implement `list_accessible` as full-table scan |
| KI-03 | Explicit `workspace_id` bypasses `PER_SESSION` | **PRESENT** | No for Phase 1 CRUD; **yes** before multi-employee invoke | Reject/ignore untrusted client `workspace_id` unless a controlled share grant exists; namespace ids |
| KI-04 | Docker host workdir bind `:rw`; skills copied writable | **PRESENT** | No for Phase 1 | Prefer image-baked skills, separate rw data volume, or non-Docker backend; do not mount secrets into `basedir` |

## Evidence pointers

| ID | Primary paths |
| --- | --- |
| KI-01 | `src/agentscope/workspace/_opensandbox/_opensandbox_workspace.py` (`prepare_for_reuse`, `_renewal_not_found`); `_opensandbox_backend.py` (`overwrite_file` skips lease); manager cache TTL 3600s vs sandbox lease 300s |
| KI-02 | `src/agentscope/app/access/_policy.py` (`resolve_accessible` / `can_edit` default to `list_accessible`); storage list APIs are owner-scoped |
| KI-03 | `src/agentscope/app/_router/_session.py` (explicit `workspace_id` always wins); `workspace_manager/_base.py` (`IsolationPolicy`, cache key = workspace id only) |
| KI-04 | `src/agentscope/workspace/_docker/_docker_workspace.py` (`Binds` `:rw`); `workspace/_base.py` skill seed copy into writable partition |

## Stage posture

- Phase 1 (Expert management portal + Casdoor minimum): **accept** KI-01/02/04 as tracked risks; document KI-03 as a hard gate before employee Session/Workspace isolation (stage 2 / 4A).
- No core patch request is opened in this stage. If a patch becomes necessary later, raise a separate ADR + change request (PRD-00 §9.2).
