# Handover to Phase 03 (V1.1)

## Reuse — do not rewrite

1. Runtime employee subject mapping contract (`employee-subject-mapping.md`)
2. Admin Actor / Console management identity (`identity-chain-boundaries.md`)
3. Expert grant / decision / subscription APIs
4. `auth_epoch` / subject & expert versions + Outbox
5. Session/Workspace **binding** APIs and continuous auth checkpoints
6. Audit with `actor_context`

## Not delivered / BLOCKED

- Live external Agent→AgentScope employee protocol proof (G-02-01)
- Multi-employee edge identities (G-02-03)
- Confirmed org source (G-02-04)
- Physical Workspace/runsc isolation (G-02-07/08)
- Hindsight memory isolation (G-02-09) — baseline change request pending

## Phase 3 must

Consume Phase-2 authz core for Skill/MCP/Knowledge assembly authorization;
never reimplement grants/epoch or mix Admin Actor with Runtime Employee.
