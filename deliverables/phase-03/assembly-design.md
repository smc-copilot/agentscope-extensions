# Assembly design — Extension MCP proxy

## Sequence (first invocation, expert with active plan)

```mermaid
sequenceDiagram
    participant Emp as Runtime employee
    participant Ext as Extension API
    participant Inv as InvocationService
    participant Asm as AssemblyService
    participant AS as AgentScope native
    participant MCP as /internal/mcp proxy

    Emp->>Ext: POST /api/v1/invocations
    Ext->>Inv: create_invocation
    Inv->>Asm: ensure_assembly (hook)
    Asm->>AS: upload_workspace_skill / add_workspace_mcp
    Note over Asm,MCP: MCP url points to Ext proxy + assembly token
    Asm-->>Inv: READY | DEGRADED | FAILED
    Inv->>AS: send_chat (if READY/DEGRADED)
    AS->>MCP: tool call (via configured proxy)
    MCP->>MCP: check_resource_access + forward upstream
```

## Ownership

- **Plan revision** locked at assembly create per `session_id`.
- **Grants** (`resource_grant`) scoped to `assembly_id` for `tool:invoke` / `knowledge:read`.
- **Secrets**: `ASEXT_CRED_*` via `EnvCredentialResolver` only; never stored in plan JSON.

## Failure modes

- Required item failure → assembly `FAILED` → `ASSEMBLY_FAILED` on invoke.
- Optional only → `DEGRADED`; invoke allowed if hook accepts degraded state.
- Concurrent first requests share one `PREPARING` row (unique `session_id`).