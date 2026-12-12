# Phase 02 deliverables — PRD-02 V1.1 企业专家授权与会话隔离

**Verdict: PASS_WITH_LIMITATIONS** — V1.1 gap-close engineering complete; **formal acceptance BLOCKED** on G-02-01～09 (except eng multi-instance).

Package: `agentscope-extensions` **0.5.1**  
Branch: `feature/phase-2-authz-isolation`  
Base: `main@a428a44`  
PRD: **PRD-02 V1.1** · Baseline: **V1.4**

## Verdict summary

| Area | Result | Notes |
| --- | --- | --- |
| Dual identity Admin vs Runtime | PASS (eng) | `actor_context` + API gates |
| Authz / subscriptions / epoch | PASS (eng) | Unit + OpenAPI |
| Multi-instance revoke 100 rounds | PASS (eng, synthetic) | Formal multi-employee still BLOCKED |
| Session/Workspace binding API | PASS (eng) | Physical isolation BLOCKED |
| Console Admin Actor | PASS (eng) | Forces `X-AS-Actor-Context: admin` |
| G-02-01 External Agent protocol | **BLOCKED** | |
| G-02-02 Console live IdP evidence | **PARTIAL / BLOCKED formal** | |
| G-02-03 Two employees | **BLOCKED** | |
| G-02-04 Org source | **BLOCKED** | |
| G-02-05 SA ≠ employee | **DOCUMENTED** | |
| G-02-06 Multi-instance env | **ENG PASS** | |
| G-02-07 Workspace/PER_SESSION | **BLOCKED** | |
| G-02-08 runsc/OpenSandbox | **BLOCKED** | |
| G-02-09 / WP-02-H Hindsight | **BLOCKED** | Baseline change request filed |

## Pack index (V1.1 §17)

Includes `identity-chain-boundaries.md`, `employee-subject-mapping.md`,
`tests/identity-subject-mapping-report.md`, `database/migrations/`,
`evidence/junit-results.xml`, Hindsight BLOCKED stubs +
`baseline-change-request-wp02-h.md`.
