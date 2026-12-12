# Scope and handover — Phase 03

## In scope (delivered in code)

- Expert resource plan CRUD (draft, validate, activate) with schema **v7**
- Session assembly record, item results, resource events and grants
- Invocation assembly hook (Phase 2 entry unchanged)
- Internal MCP proxy with assembly token
- Console minimal resource editor

## Reused from Phase 2 (do not rewrite)

- Admin vs Runtime actor, authz grants, session bindings, invocation API
- `AgentScopeClient` session/chat and workspace APIs

## BLOCKED / deferred

| Item | Status |
| --- | --- |
| Real WeKnora employee ACL | BLOCKED |
| Attachment 4× Skill industry analyst | BLOCKED |
| runsc / workspace RO mounts | BLOCKED |
| Live baidu MCP / production egress | BLOCKED |
| `resume_assembly` HTTP | Internal only (service method partial) |

## Inputs from Phase 2

See `deliverables/phase-02/handover-to-phase-03.md`.