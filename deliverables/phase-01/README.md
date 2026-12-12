# Phase 01 deliverables — PRD-01 Expert management platform

**Verdict: PASS_WITH_LIMITATIONS** (owner sign-off required)

Package: `agentscope-extensions` **0.4.0**  
Branch: `feature/phase-1-prd01-closeout`  
Scope: enterprise Expert Console + Expert API for `platform_admin` / `expert_developer`. **Not** Octop employee invocation (stage 4A).

## Verdict summary

| Area | Result |
| --- | --- |
| Expert CRUD, archive, taxonomy, health tri-state | PASS |
| Gateway-aware AgentScope adapter (v2.0.13 @ 192.168.99.69:18081) | PASS |
| Console filters / edit / 401-403 logout | PASS |
| OpenAPI ↔ FastAPI route contract | PASS |
| Live scenarios A/B/C/E (+ mock D) | PASS |
| T1-03 live Casdoor forwarder | **BLOCKED** |
| T1-04 / S1-15 employee native UI account | **LIMITATION** (only `admin` Basic user) |
| S1-04 per-user Agent visibility via public entry | **LIMITATION** (service account) |
| Applying `.github/workflows/ci.yml` | **OPEN** (needs `workflow` OAuth scope) |

## Pack contents

- `requirement-scope.md`, `implementation-matrix.md`, `architecture-and-api.md`, `source-commit.md`
- `database/schema.md`, `contracts/expert-api-v1.yaml`, `config/config-template.md`
- `tests/test-cases.md`, `tests/junit-*.xml`, `tests/integration-report.md`
- `evidence/`, `known-issues.md`, `deployment-notes.md`, `handover-to-phase-02.md`
