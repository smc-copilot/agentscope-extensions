# AgentScope Extensions

Enterprise extensions for [AgentScope](https://github.com/agentscope-ai/agentscope).
This is the **only code home** for identity, authorization, adapters, assembly,
invocation, metering, expert-bundle governance, and (later) the Expert Console.

The AgentScope fork (`smc-copilot/agentscope`) stays a clean upstream mirror
plus minimum core patches. Business code does not go there.

**Status:** Phase 2 expert asset management (plan §8) is implemented in
`packages/python` with in-memory backends. Historical adapter source is
still **not located**. Phase 1 runtime security and Phase 3 Console are
not in this tree.

## Repository duties

| Repository | Duty | Business code |
| --- | --- | --- |
| `smc-copilot/agentscope` | Upstream fork, version tracking, minimum core patches | No |
| `smc-copilot/agentscope-extensions` (this repo) | Enterprise backend, adapters, plugins, later Console | **Yes — unique home** |
| Deployment config repo (to be confirmed) | Compose, reverse proxy, env templates, image lists | Deploy assets only |

Production secrets never enter Git. Development examples may later live under
`deploy/` once they exist; this init PR does not add them.

## AgentScope baseline

| Role | Version | Evidence |
| --- | --- | --- |
| Production candidate | official tag **v2.0.13** | commit `2a736ad65c8be91f59717bb6093af0d8f7633a98` |
| Tracking / evaluation only | fork `main` **2.0.14dev** | not a production baseline |

The Python package extra `agentscope` pins `agentscope==2.0.13` (upstream PyPI
when the fork has no local patches). Expert management does not import
AgentScope; install the extra when Phase 1 adapter code lands.

```bash
pip install -e ".[dev]"
pip install -e ".[dev,agentscope]"   # when you need the core
```

## Install, lint, test

Requires Python 3.11+.

```bash
python -m pip install -e ".[dev]"
ruff check packages/python/src tests
ruff format --check packages/python/src tests
python -m pytest tests/unit
pre-commit install   # optional local hook
```

CI runs the same lint, unit tests, and `python -m build` on pull requests.

## Layout

`packages/python` is the implemented backend package. `packages/contracts`
holds the ExpertBundle JSON Schema. Console is not started.

```text
.
├── packages/python/src/agentscope_extensions/
│   ├── bundle/
│   ├── release/
│   ├── evaluation/
│   └── expert.py
├── packages/contracts/json-schema/
├── tests/unit/
└── docs/
    ├── adr/
    ├── phase-0/
    └── phase-2/
```

## Current release gate

Expert-management §8.3 items that can run locally are covered by
`tests/unit/test_phase2_acceptance.py`. Live DeepEval, Promptfoo, Langfuse,
WeKnora, and PostgreSQL are **not verified**. Adapter source claimed in
earlier drafts is **not located**; see
[`docs/phase-0/existing-adapter-location.md`](docs/phase-0/existing-adapter-location.md).

## License

Apache License 2.0.
