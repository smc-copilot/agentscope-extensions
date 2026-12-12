# Phase 2: expert asset management

Requirement IDs: **P2-A, P2-B, P2-C, P2-D**, acceptance **§8.3 / G3**.

This package implements ExpertBundle governance in process. It does not
modify AgentScope core, does not add the Expert Console, and does not
talk to live Casdoor, Redis, PostgreSQL, WeKnora, NEW-API, Langfuse,
DeepEval, Promptfoo, or object storage unless a runner is injected.

## Modules

| Module | Plan | What it does |
| --- | --- | --- |
| `agentscope_extensions.bundle` | P2-A | JSON Schema, YAML archive, SHA-256, Ed25519 signature, secret rejection |
| `agentscope_extensions.release` | P2-B/C | Dependency lock, missing/revoked checks, draft→publish, audit, saga, rollback |
| `agentscope_extensions.evaluation` | P2-D | Local eval adapter, DeepEval/Promptfoo ports, evidence bound to a version |
| `agentscope_extensions.expert` | composition | `create_expert_management()` wires in-memory backends |

## Local usage

```python
from agentscope_extensions import create_expert_management

mgmt = create_expert_management()  # empty catalog; tests populate one
```

In-memory backends are the default. PostgreSQL and object storage are
not implemented.

Published and deprecated versions are immutable: they cannot be
re-signed or re-evaluated. Evaluation evidence is bound to the
`ExpertVersion` record and evidence store using the bundle hash that
was actually evaluated; the signed payload is not rewritten.

## Not verified here

- Live DeepEval or Promptfoo process execution
- Langfuse trace export (the field exists; no collector was called)
- WeKnora / Skill Hub / sandbox image pulls
- Multi-instance approval with PostgreSQL
- Phase 3 Console UI
