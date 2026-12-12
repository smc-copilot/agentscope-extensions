# AgentScope Extensions

Enterprise extensions for [AgentScope](https://github.com/agentscope-ai/agentscope).
This is the **only code home** for identity, adapters, Expert Console, and later
governance features.

The AgentScope fork (`smc-copilot/agentscope`) stays a clean upstream mirror
plus minimum core patches. Business code does not go there.

**Status:** Phase 1 Expert management (CRUD API + Console) on this branch.
Default auth is Mock JWT (`ASEXT_AUTH_MODE=mock`); switch to Casdoor JWKS when
a tenant is available. Historical P0–P3 adapter source remains unlocated;
Phase 1 is green-field against the Phase 0 API baseline.

## Layout

```text
packages/python/src/agentscope_extensions/   # Expert API, auth, AgentScope adapter
packages/console/                            # Expert Console (Vite + React)
packages/contracts/openapi/                  # Expert API OpenAPI
docs/phase-1/expert-console.md               # Runbook and acceptance map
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
JWT issuance, Casdoor settings, and native UI gateway requirements.

## Test

```bash
ruff check packages/python/src tests
ruff format --check packages/python/src tests
python -m pytest tests/unit
cd packages/console && npm run lint && npm run build
```
