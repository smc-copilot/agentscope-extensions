# Phase 0 audit deliverables (PRD-00 V1.0) — SUPERSEDED

> **Superseded by** [`deliverables/phase-00/`](../../deliverables/phase-00/)
> for **PRD-00 V1.1**. See [`SUPERSEDED.md`](./SUPERSEDED.md). Keep this tree
> for historical evidence only; do not use V1.0 adapter gates or
> “Extension verifies Casdoor JWT” wording for acceptance.

- Date: 2026-12-12
- PRD: `PRD-00 AgentScope 扩展仓库初始化、现有代码审计与迁移 V1.0`
- Stage baseline: `AgentScope 企业专家管理平台产品阶段基线 V1.2`
- Audited AgentScope commit: `64e1ac65338a71e6f115461d03938d3eca522dbf` (version file `2.0.14dev`)
- Extension engineering baseline: `chore/repository-init` @ `8578597944098191193e0d413ad6abe8e3e15956`
- Product branch referenced (not merged into this audit): `feature/expert-management` @ `1e7adddecc64161269eb1babe96ef031238a37d4`
- Audit branch: `docs/phase-00-audit` (based on `chore/repository-init`, not on expert-management)
- Stage verdict: **PASS_WITH_LIMITATIONS** (pending project-owner sign-off)

Facts, historical claims, inferences and recommendations are labelled separately
in each file. Nothing in this directory authorises Phase 1 development.

## Layout

```text
audit/phase-00/
├── README.md
├── repository/
│   ├── agentscope-fork-baseline.md
│   ├── extension-repository-baseline.md
│   ├── upstream-version-matrix.md
│   └── github-governance-gap.md
├── adapter/
│   ├── adapter-repository-identity.md
│   ├── adapter-module-inventory.csv
│   ├── adapter-p0-p3-mapping.md
│   ├── adapter-migration-decision.csv
│   └── adapter-test-report.md
├── native-api/
│   ├── agentscope-native-api-matrix.csv
│   ├── extension-points.md
│   └── compatibility-test-report.md
├── security/
│   ├── unauthenticated-route-inventory.csv
│   ├── route-access-decision.md
│   └── known-issues-impact.md
├── engineering/
│   ├── extension-build-baseline.md
│   ├── ci-baseline.md
│   ├── branch-and-pr-rules.md
│   └── phase-01-input-baseline.md
└── evidence/
    ├── acceptance_manifest.json
    ├── junit-results.xml
    ├── test-logs/
    └── source-manifests/
```

## Acceptance summary

| ID | Item | Verdict | Evidence |
| --- | --- | --- | --- |
| P00-01 | Extension initialisation | PASS | `engineering/extension-build-baseline.md`, `evidence/` |
| P00-02 | Git collaboration baseline | PASS_WITH_LIMITATIONS | `engineering/branch-and-pr-rules.md`, `repository/github-governance-gap.md` |
| P00-03 | Adapter location | **NOT_FOUND (closed)** | `adapter/adapter-repository-identity.md` |
| P00-04 | P0-P3 module audit | **NOT_FOUND (closed)** | `adapter/adapter-p0-p3-mapping.md` |
| P00-05 | Historical test audit | **NOT_FOUND (closed)** | `adapter/adapter-test-report.md` |
| P00-06 | Migration | **NOT_APPLICABLE** | `adapter/adapter-migration-decision.csv` |
| P00-07 | AgentScope version baseline | PASS | `repository/upstream-version-matrix.md` |
| P00-08 | Native API contract | PASS_WITH_LIMITATIONS | `native-api/` |
| P00-09 | Unauthenticated routes | PASS | `security/unauthenticated-route-inventory.csv`, `security/route-access-decision.md` |
| P00-10 | Known defects | PASS | `security/known-issues-impact.md` |
| P00-11 | Phase 1 input baseline | PASS | `engineering/phase-01-input-baseline.md` |
| P00-12 | Core non-invasion | PASS | `repository/agentscope-fork-baseline.md` |

P00-03 to P00-06 are closed as **NOT_FOUND / NOT_APPLICABLE**, not PASS. Per
PRD-00 §9.1 and §11 this requires an explicit project-owner decision before the
stage can be declared fully complete. See
`adapter/adapter-repository-identity.md` §4.

## What this audit did not do

- No AgentScope core source was modified (PRD-00 §13.1, §13.8).
- No dependency of the host environment was changed; L1 evidence was produced in
  a throwaway virtualenv outside the repository.
- No AgentScope server was started; no HTTP request was issued against a running
  instance. Native API findings are static-source findings.
- No branch protection, Actions setting, label, or PR was created on GitHub
  (PRD-00 §9.3). Governance gaps are reported, not applied.
- Octop `8092` was not contacted in any form.
