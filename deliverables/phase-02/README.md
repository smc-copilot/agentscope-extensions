# Phase 02 deliverables — PRD-02 企业授权与会话隔离

**Verdict: PASS_WITH_LIMITATIONS** — engineering closeout complete; **formal acceptance BLOCKED** on G-02-01～06.

Package: `agentscope-extensions` **0.5.0**  
Branch: `feature/phase-2-authz-isolation`  
Base on `main`: `a428a44`  
PRD: PRD-02 V1.0

## Verdict summary

| Area | Result | Notes |
| --- | --- | --- |
| Authz decision engine (DENY default, revoke barrier, subscription caps) | PASS | `docs/phase-2/decision-matrix.md` frozen |
| Grants, subscriptions, approvals, catalog / authz routes | PASS | OpenAPI merge **34 ops** OK |
| Redis auth epoch + multi-instance revoke SLA (synthetic principals) | PASS | 100 rounds @ isolated harness |
| Session / workspace binding + continuous authz | PASS | Unit + API contract |
| Expert Console (catalog, subscriptions, authorizations) | PASS | Build OK |
| Unit tests | PASS | **42** passed |
| Phase 1 Expert regression (mock identity) | PASS | Included in unit suite |
| Live Casdoor forwarder (G-02-01) | **BLOCKED** | Mock / forwarded contract only |
| Two distinct employee identities at edge (G-02-02) | **BLOCKED** | nginx Basic `admin` only |
| Non-admin native UI gate (G-02-03) | **BLOCKED** | Same as Phase 1 S1-15 |
| CI workflow in repo (G-02-04) | **BLOCKED** | Proposed workflow; needs `workflow` OAuth scope |
| AgentScope HTTP principal (G-02-05) | **BLOCKED** | Gateway / forwarder path documented; not live |
| Enterprise org / dept source (G-02-06) | **BLOCKED** | Mapping tables + fixtures only |
| PER_SESSION / runsc workspace isolation | **BLOCKED** | `runsc` missing on harness host |
| WP-02-H Hindsight integration | **DEFERRED** | Pending product confirmation |

## Pack contents

| Document | Purpose |
| --- | --- |
| `requirement-scope.md` | PRD-02 scope in / out |
| `authorization-model.md` | Roles, permissions, conflict rules |
| `role-and-permission-matrix.csv` | Machine-readable matrix |
| `subscription-lifecycle.md` | Request → approve → grant |
| `auth-epoch-design.md` | Redis subject/expert versions |
| `trusted-identity-and-org-mapping.md` | Forwarded principal + org tables |
| `session-workspace-isolation.md` | Binding model and gaps |
| `api/authorization-api-v1.yaml` | Contract snapshot |
| `database/schema.md` | SQLite v4 + PostgreSQL reference |
| `config/config-template.md` | `ASEXT_*` for authz / Redis / storage |
| `tests/*.md` | Matrices and harness reports |
| `evidence/` | Manifest + remote harness log |
| `known-issues.md`, `deployment-notes.md`, `handover-to-phase-03.md` | Ops + next phase |

Owner sign-off required before treating formal acceptance as complete.