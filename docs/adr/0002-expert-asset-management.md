# ADR 0002: Expert asset management implemented in this repository

- Status: Accepted
- Date: 2026-12-12
- Requirement IDs: P2-A, P2-B, P2-C, P2-D, G3 / plan §8

## Context

Development plan V1.0 Phase 2 turns a one-off expert runtime config into a
versioned, signed, approvable ExpertBundle. Plan §6.3 says to migrate an
existing adapter instead of rewriting it. A second GitHub search on
2026-12-12 still did not locate that adapter (see
`docs/phase-0/existing-adapter-location.md`). The project owner asked to
implement expert-management functionality in `agentscope-extensions` first,
and to leave the Expert Console (Phase 3) for later.

External systems named in the plan (PostgreSQL, object storage, DeepEval,
Promptfoo, Langfuse, WeKnora) may be unavailable in this environment.

## Decision

1. Implement P2-A/B/C/D as domain modules `bundle`, `release`, and
   `evaluation` under `packages/python`.
2. Keep AgentScope as an optional published extra (`==2.0.13`). Expert
   management does not import AgentScope core and does not patch it.
3. Put live backends behind ports. Ship in-memory catalog, audit log,
   saga store, runtime snapshots, and a local evaluation adapter so §8.3
   can be tested without Casdoor, Redis, PostgreSQL, WeKnora, NEW-API,
   Langfuse, DeepEval, Promptfoo, or object storage.
4. DeepEval and Promptfoo adapters exist as interfaces; they raise
   `IntegrationNotConfiguredError` until a runner is injected. Live
   execution is **not verified**.
5. Do not add `packages/console`, FastAPI app routers, identity,
   assembly, invocation, metering, or a second agent runtime.

## Consequences

- Historical 43-module / 1029-test claims remain unlocated.
- Phase 1 identity/isolation/invocation is still not implemented; this
  slice is expert governance only.
- Replacing in-memory stores with PostgreSQL/object storage is follow-up
  work, not claimed as done.
- Published bundles are immutable; evaluation evidence is bound via the
  version record and evidence store, not by rewriting the signed payload.
