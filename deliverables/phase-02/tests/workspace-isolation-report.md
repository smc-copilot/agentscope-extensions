# Workspace isolation report

## Requirement (PRD-02)

PER_SESSION workspaces with OS-level isolation (target: gVisor `runsc`) so one employee session cannot access another's files or network namespace.

## Implementation (0.5.0)

- Data model: `workspace_binding.runtime_ref` reserved for sandbox handle.
- API: create binding allocates `workspace_id`; no host sandbox launcher in Extension.

## Harness check

On 192.168.99.69 isolated deploy:

```text
runsc: NOT FOUND
```

## Tests

| Level | Coverage | Result |
| --- | --- | --- |
| Unit | Binding rows scoped to `employee_id` | PASS |
| Unit | Manager-only workspace GET | PASS |
| Live | Cross-tenant FS/network isolation | **BLOCKED** |

## Verdict

**BLOCKED** — logical binding only; formal workspace isolation evidence deferred until `runsc` (or approved runtime) is installed and wired to `runtime_ref`.