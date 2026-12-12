# Handover to Phase 4A

## Reuse

1. Phase 2 invocation and session bindings — external clients must not bypass
2. Phase 3 `ensure_assembly` / plan revision locking per session
3. MCP proxy pattern: Extension holds credentials; experts see scoped tools only
4. `resource_grant` checks for tool and knowledge refs
5. Assembly states: `PREPARING`, `READY`, `DEGRADED`, `FAILED`, `REVOKED`, `RELEASED`

## Contracts for external clients

- Distinguish preparation vs execution failures (`ASSEMBLY_FAILED` vs task errors)
- Pass only business input + session refs; no employee skill/key assembly client-side
- Surface degraded capability messaging without leaking restricted resource metadata

## Not in Phase 3

- Octop / MCP Server outward exposure (Phase 4A)
- Thread mapping and bidirectional file sync