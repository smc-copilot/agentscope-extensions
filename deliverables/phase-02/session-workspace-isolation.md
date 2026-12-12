# Session and workspace isolation

## Server-side binding

Each protected invoke flow can create:

1. **`session_binding`** — ties `session_id` to `employee_id`, `expert_id`, `agent_id`, packed `auth_version`, status.
2. **`workspace_binding`** — ties `workspace_id` to session; optional `runtime_ref` for future sandbox runtime.

Services: `SessionBindingService` (`sessions/binding.py`).

## Continuous authorization

| Step | Check |
| --- | --- |
| Create | `ensure_can(..., expert:invoke)` + snapshot versions |
| Authorize | Re-run authz decision + epoch (`stale` → deny) |
| Revoke | Mark session revoked; invalidate continuation |

Employees cannot read arbitrary workspace metadata; managers use `GET /workspaces/{id}/binding` per route policy.

## Intended runtime isolation (PER_SESSION)

PRD-02 targets **one workspace per session** with OS-level isolation (e.g. gVisor `runsc`) for tenant separation.

**0.5.0 status**: `runtime_ref` is persisted but **no runsc** on harness host → **BLOCKED** for formal workspace isolation evidence.

## What is proven in 0.5.0

- Logical isolation: bindings scoped by `employee_id` / `expert_id`; authz deny prevents cross-subject reuse.
- Epoch invalidation after revoke blocks stale session continuation (unit + API tests).
- **Not proven**: cross-container filesystem/network isolation, sandbox escape resistance.

See `tests/workspace-isolation-report.md` and `tests/session-recovery-report.md`.