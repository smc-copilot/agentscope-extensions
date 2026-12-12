# AgentScope Extensions

Enterprise extensions for [AgentScope](https://github.com/agentscope-ai/agentscope).
This is the **only code home** for identity, authorization, adapters, assembly,
invocation, metering, expert-bundle governance, and (later) the Expert Console.

The AgentScope fork (`smc-copilot/agentscope`) stays a clean upstream mirror
plus minimum core patches. Business code does not go there.

**Status:** repository initialization (REP-01–REP-09 / P0-01). No business
features yet. Do not treat this tree as a migrated adapter codebase.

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
when the fork has no local patches). The skeleton does not import AgentScope;
install the extra when adapter code lands.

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

## Layout (first slice)

The development plan lists a full multi-package tree. This PR only creates
what initialization needs. `packages/python` is the only implemented package.
Empty placeholders for Console, contracts, deploy, and business modules are
not created in advance.

```text
.
├── README.md
├── CONTRIBUTING.md
├── CHANGELOG.md
├── pyproject.toml
├── .pre-commit-config.yaml
├── .github/workflows/ci.yml
├── packages/python/src/agentscope_extensions/
├── tests/unit/
└── docs/
    ├── adr/
    └── phase-0/
```

## Current release gate

Phase 1 business work (Casdoor gateway, Redis revocation, SkillHub, Octop MCP
proxy, ExpertBundle, Console, DGO Hub) must wait for Phase 0. Adapter source
claimed in earlier drafts is **not located**; see
[`docs/phase-0/existing-adapter-location.md`](docs/phase-0/existing-adapter-location.md).
Do not regenerate a substitute implementation from module names.

## License

Apache License 2.0.
