# Phase 2 status matrix (PRD-02 V1.1 §3)

Re-verified against `main@a428a44`, branch `feature/phase-2-authz-isolation`,
and isolated harness notes on `192.168.99.69`. Historical Phase-1 BLOCKED
items are clues only — each row is re-checked.

| Capability | Category | Evidence | Notes |
| --- | --- | --- | --- |
| Expert CRUD / archive / taxonomy | Implemented + evidence | Phase-01 deliverables, unit suite | Keep; no rebuild |
| Principal mock + forwarded proof | Implemented; live Casdoor unproven | Unit + identity-contract | G-02-01 runtime protocol still BLOCKED |
| Dual Admin vs Runtime chain | Gap → implementing V1.1 | Code before gap-close mixed contexts | WP-02-0 V1.1 |
| Grants / subscriptions / decision | Implemented + unit evidence | `authz/`, OpenAPI 34 ops | Synthetic principals |
| auth_epoch + Outbox + Fail-Closed | Implemented; Redis fault partial | Unit + remote SLA 100 rounds | Engineering SLA ≠ formal (synthetic) |
| Session/Workspace binding API | Implemented + unit | `sessions/binding.py` | Physical isolation BLOCKED |
| Runtime continuous checkpoints | Implemented (hooks) | `runtime/checkpoints.py` | No Octop; generic only |
| Console catalog/authz pages | Implemented + build | Console dist build OK | Admin entry only |
| Multi-instance revoke ≤1s | Field verified (synthetic) | revoke SLA 100 rounds | G-02-06 env OK for eng; formal multi-employee BLOCKED |
| PER_SESSION / runsc isolation | Not verified | runsc MISSING on harness host | G-02-07/08 BLOCKED |
| Hindsight employee memory | Not available | No API/deploy in tree or host docs | G-02-09 → baseline change |
| Org/dept authoritative source | Mapping tables only | `department` / `role_binding` | G-02-04 BLOCKED pending confirmation |
| CI workflow file in `.github` | Proposed only | `docs/phase-1/ci-workflow.proposed.yml` | Not a V1.1 G-02 gate; known issue |

## Gate remap (V1.0 → V1.1)

| V1.1 | Meaning | Prior V1.0 map | Status |
| --- | --- | --- | --- |
| G-02-01 | External Agent→AgentScope employee protocol evidence | ~G-02-01/05 | **BLOCKED** |
| G-02-02 | Console admin identity independent of employee Header | new emphasis | **PARTIAL** (mock/forwarded Admin Actor; live entry TBD) |
| G-02-03 | ≥2 distinct employees + depts in test path | ~G-02-02 | **BLOCKED** (nginx Basic `admin`) |
| G-02-04 | Org/role data source confirmed | ~G-02-06 | **BLOCKED** |
| G-02-05 | Extension Basic SA→AgentScope not mistaken for employee | ~G-02-05 | **DOCUMENTED / BLOCKED for employee-isolation claims** |
| G-02-06 | Isolated Redis/PG multi-instance for SLA | env | **ENG PASS** (synthetic); formal still limited |
| G-02-07 | Workspace ID vs PER_SESSION measured | new | **BLOCKED** (no safe live probe without runsc/sandbox) |
| G-02-08 | runsc / OpenSandbox ready | implicit | **BLOCKED** (`runsc` MISSING) |
| G-02-09 | Hindsight interface/namespace | deferred WP-02-H | **BLOCKED** → baseline change request |

Frozen decisions: default DENY; revoke barrier wins; subscription caps at discover/invoke;
single-level approve; no self-approve; Admin Actor ≠ Runtime Employee in audit.
