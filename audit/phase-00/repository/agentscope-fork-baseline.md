# AgentScope fork baseline (P00-07, P00-12)

- Date: 2026-12-12
- Audited working tree: `d:\git\agents-platform\agentscope`
- Method: local read-only `git` inspection and source search. No network fetch
  succeeded from this environment (SSH key not available), so remote tag and
  branch state could not be refreshed.

## 1. Facts

| Item | Value |
| --- | --- |
| Remote `origin` | `git@github.com:smc-copilot/agentscope.git` (fetch + push) |
| Remote `upstream` | **not configured** |
| Current branch | `main`, tracking `origin/main` |
| HEAD | `64e1ac65338a71e6f115461d03938d3eca522dbf` |
| HEAD subject | `fix(tool): keep an attached cp/mv target directory visible to Bash path checks (#3668)` |
| HEAD date | 2026-12-10 18:36:28 +0800 |
| Version file | `src/agentscope/_version.py` → `__version__ = "2.0.14dev"` |
| Version wiring | `pyproject.toml` uses `dynamic = ["version"]` from `agentscope._version.__version__` |
| Local tags | **0** |
| Workflow files | 14 under `.github/workflows/` |

`2.0.14dev` is an upstream development marker, not a release. It must not be
recorded as `v2.0.13` (PRD-00 §4.1, FR-00-07).

## 2. Core non-invasion check (P00-12)

Whole-tree search for enterprise markers:

| Pattern | Matches |
| --- | --- |
| `agentscope_extensions` | 0 |
| `casdoor` | 0 |
| `octop` | 0 |
| `ExpertBundle` | 0 |
| `auth_epoch` | 0 |
| `smc-copilot` in source | 0 (appears only in the `origin` URL) |
| `ExpertConsole` / `expert console` | 0 |

Loose `expert` matches exist only in upstream test and i18n copy, for example
`tests/service_team_tools_test.py` and
`examples/web_ui/frontend/src/i18n/locales/en.json`.

No directory under `src/` matches `*enterprise*` or `*extension*`. No adapter
package exists under `src/agentscope/app/`. Incidental `adapter` hits are
upstream features (`tool/_adapters.py`, mem0 `_agentscope_adapter.py`, DingTalk
enterprise directory, Gemini enterprise env flags).

**Verdict: PASS.** This fork carries no enterprise business code at
`64e1ac65`.

## 3. Limitations

- No second clone of `agentscope-ai/agentscope` at the same SHA was available,
  so a line-by-line upstream diff was not executed. The claim "identical to
  upstream `main`" is carried over from the 2026-12-12 read-only GitHub check
  recorded in the stage baseline and was **not** re-verified here.
- `git ls-remote --tags origin` exits 128 in this environment. Remote tag and
  release state is therefore unverified today.
- README in the fork still points at `agentscope-ai` documentation URLs. That is
  an upstream artefact, not a local patch.

## 4. Structural map used by later sections

| Area | Path |
| --- | --- |
| App factory | `src/agentscope/app/_app.py` (`create_app`) |
| Public export | `src/agentscope/app/__init__.py` |
| Dependency providers | `src/agentscope/app/deps.py` |
| HTTP routers | `src/agentscope/app/_router/` |
| Request/response schemas | `src/agentscope/app/_router/_schema/` |
| Resource access policy | `src/agentscope/app/access/_policy.py` |
| Workspace managers | `src/agentscope/app/workspace_manager/` |
| Workspace backends | `src/agentscope/workspace/` (`_opensandbox`, `_docker`, `_k8s`, `_e2b`, `_daytona`, `_bubblewrap`, `_applecontainer`, `_mcp_gateway`) |
| Tool permission engine | `src/agentscope/permission/` |
