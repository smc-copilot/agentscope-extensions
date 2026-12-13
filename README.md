# AgentScope Extensions

Enterprise extensions for [AgentScope](https://github.com/agentscope-ai/agentscope).
This is the **only code home** for Expert Console, adapters, and later
governance features. Casdoor login / JWT authenticity stay with **AgentScope
native identity**; this repo consumes a trusted principal and authorizes Expert ops.

The AgentScope fork (`smc-copilot/agentscope`) stays a clean upstream mirror
plus minimum core patches. Business code does not go there.

**Status:** Phase 1 Expert management is on `main`. Auth defaults to
`ASEXT_AUTH_MODE=forwarded` (AgentScope-forwarded identity) with
`ASEXT_NATIVE_IDENTITY_MODE=forwarded_header`; Mock JWT
(`ASEXT_AUTH_MODE=mock`) must be opted into explicitly for local work and is
rejected in production. Phase 0 V1.1 closeout lives in
`deliverables/phase-00/` (no historical Adapter migration gate; no Extension
Casdoor stack).

## Layout

```text
packages/python/src/agentscope_extensions/   # Expert API, authz, AgentScope adapter
packages/console/                            # Expert Console (Vite + React)
packages/contracts/openapi/                  # Expert API OpenAPI
docs/phase-1/expert-console.md               # Runbook and acceptance map
docs/phase-1/identity-boundary.md            # Native vs Extension identity split
deliverables/phase-00/                       # PRD-00 V1.1 Stage 0 pack
```

## AgentScope baseline

| Role | Version | Evidence |
| --- | --- | --- |
| Production candidate | official tag **v2.0.13** | commit `2a736ad65c8be91f59717bb6093af0d8f7633a98` |
| Tracking / evaluation only | fork `main` **2.0.14dev** | not a production baseline |

The adapter calls AgentScope over HTTP. Optional extra `agentscope==2.0.13`
is only for in-process embedding.

## Quick start

```bash
# API
python -m pip install -e ".[dev]"
agentscope-extensions-api

# Console
cd packages/console && npm install && npm run dev
```

See [`docs/phase-1/expert-console.md`](docs/phase-1/expert-console.md) for Mock
token issuance, forwarded-identity headers, and native debug jump settings.

## Test

```bash
ruff check packages/python/src tests
ruff format --check packages/python/src tests
python -m pytest tests/unit
cd packages/console && npm run lint && npm run build
```
