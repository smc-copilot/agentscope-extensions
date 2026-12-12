# Phase 03 deliverables — PRD-03 V1.0 企业专家运行资源自动装配

**Verdict: PASS_WITH_LIMITATIONS** — engineering complete for plan/assembly/MCP proxy path; **formal acceptance BLOCKED** on real WeKnora, live MCP assets, SkillHub four-skill industry analyst, and runsc/OpenSandbox.

Package: `agentscope-extensions` **0.7.0**  
Branch: `feature/phase-3-resource-assembly`  
PRD: **PRD-03 V1.0** · Baseline: **V1.5**

## Summary

| Area | Result | Notes |
| --- | --- | --- |
| Resource plan draft / validate / activate | PASS (eng) | Schema v7, optimistic `base_revision` |
| Session assembly + invocation hook | PASS (eng) | Skill push via workspace upload API |
| MCP Extension proxy + grants | PASS (eng) | `X-AS-Assembly-Token`, `tool:invoke` |
| Console 运行资源 tab | PASS (eng) | JSON editor P0 |
| WeKnora employee scope | **BLOCKED** | `FakeWeKnoraProvider` in tests |
| Industry analyst 4× Skill | **BLOCKED** | `examples/industry-analyst.blocked.md` |
| runsc / RO mount isolation | **BLOCKED** | Push path chosen, no RO mount |
| Baidu / live MCP upstream | **BLOCKED** | Fakes + env cred refs only |

## Pack index

See `scope-and-handover.md`, `native-capabilities.md`, `assembly-design.md`,
`resource-plan.schema.json`, `tests/acceptance-matrix.md`,
`evidence/acceptance_manifest.json`, `handover-to-phase-04a.md`.