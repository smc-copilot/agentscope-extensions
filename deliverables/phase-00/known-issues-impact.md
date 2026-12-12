# Known issues impact for Phase 1/2 (FR-00-08)

- Date: 2026-12-12
- AgentScope commit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Constraint: document only; **do not patch AgentScope core** in Phase 0

## Matrix

| ID | Issue | Phase 1 impact | Extension handling |
| --- | --- | --- | --- |
| KI-EXT-01 | Agent create succeeds, Expert SQLite persist fails | Orphan Agent | `delete_agent` compensation in `ExpertService.create_expert` |
| KI-EXT-02 | Expert soft-deleted; native Agent remains | Binding drift if reused | Soft-delete archives Expert only; health check on detail |
| KI-EXT-03 | AgentScope timeout / 5xx | Create/bind/health fail | Map to 502 / unhealthy; no silent success |
| KI-03 | Explicit `workspace_id` bypasses `PER_SESSION` | Not used by Phase 1 Expert CRUD | Hard gate before multi-employee session isolation (Phase 2+) |
| KI-01 | OpenSandbox stale handles | Not Phase 1 path | Track for later invoke/sandbox stages |
| KI-02 | Access policy full-list filter | DenyAll default OK for Phase 1 | Indexed IAM later |
| KI-04 | Docker workdir `:rw` | Not Phase 1 path | Track for sandbox stages |
| KI-AUTH | No Casdoor in AgentScope source | SSO integration acceptance blocked | Use forwarded contract; do not reimplement JWT in Extension |

## Debug route

Native `/chat/{agent_id}` confirmed in Web UI router. Access control is deploy
gateway responsibility (`NATIVE_UI_GATE`), not Extension Casdoor.
