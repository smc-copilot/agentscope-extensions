# Phase 0 deliverables (PRD-00 V1.1)

- Date: 2026-12-12
- PRD: `PRD-00_AgentScope_Extension工程基线与原生集成接口核查_V1.1`
- Product blueprint: V1.2 / stage baseline V1.3
- Extension HEAD at closeout: `ceddf68a9b0401bb129379c0bfcbc9840fcd3dfb` (`main`)
- AgentScope audit tree: `64e1ac65338a71e6f115461d03938d3eca522dbf` (`2.0.14dev`)
- Production candidate pin: upstream `v2.0.13` @ `2a736ad65c8be91f59717bb6093af0d8f7633a98`
- Stage verdict: **PASS_WITH_LIMITATIONS** (await owner sign-off)

## Corrections vs V1.0 audit

1. **No historical Adapter project assumption.** Do not treat 43 modules / 1029
   tests / P0–P3 as stage gates. Prior `audit/phase-00/adapter/*` is
   **SUPERSEDED** (see `../audit/phase-00/SUPERSEDED.md`).
2. **No Extension Casdoor stack.** Stage 0 verifies native/Casdoor integration
   and the trusted-identity *consumption* contract only.

## Layout

```text
deliverables/phase-00/
├── README.md
├── extension-repository-baseline.md
├── ci-gap-report.md
├── agentscope-version-matrix.md
├── agentscope-agent-api-contract.md
├── existing-casdoor-auth-integration.md
├── trusted-identity-context-contract.md
├── route-access-matrix.csv
├── route-access-decision.md
├── known-issues-impact.md
├── phase-1-acceptance-input.md
└── evidence/
```

## Acceptance (V1.1 §10)

| ID | Item | Verdict | Evidence |
| --- | --- | --- | --- |
| P00-01 | Repository state | PASS | `extension-repository-baseline.md` |
| P00-02 | Engineering / CI | PASS_WITH_LIMITATIONS | `ci-gap-report.md` + `docs/phase-1/ci-workflow.proposed.yml` (formal workflow apply blocked without `workflow` scope) |
| P00-03 | AgentScope baseline | PASS_WITH_LIMITATIONS | `agentscope-version-matrix.md` (upstream ahead/behind still needs network) |
| P00-04 | Native Agent API | PASS_WITH_LIMITATIONS | `agentscope-agent-api-contract.md` (static + unit MockTransport; live HTTP not run) |
| P00-05 | Existing Casdoor auth | PASS_WITH_LIMITATIONS | `existing-casdoor-auth-integration.md` — **not present in AgentScope source**; env gap |
| P00-06 | Identity contract | PASS | `trusted-identity-context-contract.md` + unit tests |
| P00-07 | Anti-spoof boundary | PASS | `tests/unit/test_auth.py` |
| P00-08 | Route access | PASS | `route-access-matrix.csv`, `route-access-decision.md` |
| P00-09 | Known defects | PASS | `known-issues-impact.md` |
| P00-10 | Phase 1 leftovers | PASS | `phase-1-acceptance-input.md` |
| P00-11 | Core non-invasion | PASS | no AgentScope core edits in Extension work |
| P00-12 | Traceability | PASS | commits + `evidence/` |

## What this closeout did not do

- Did not re-implement Casdoor OIDC/JWKS in Extension.
- Did not modify AgentScope core or native Web UI.
- Did not contact Octop `8092`.
- Did not start a live AgentScope/Casdoor deployment (static + unit evidence only).
