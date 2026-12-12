# Extension build baseline (P00-01)

- Date: 2026-12-12
- Engineering baseline branch: `origin/chore/repository-init` @ `8578597944098191193e0d413ad6abe8e3e15956`
- Package: `agentscope-extensions` (skeleton version `0.1.0` on that commit)

## 1. Why this branch

`chore/repository-init` already satisfies FR-00-01 (installable package, pytest,
Ruff/pre-commit, CI, README/CONTRIBUTING/CHANGELOG, AgentScope version pin
notes). Re-initialising from empty `main` would duplicate that work.

This audit branch `docs/phase-00-audit` is **based on** that commit and only
adds `audit/phase-00/` documentation.

## 2. L1 evidence recorded

| Step | Result | Log |
| --- | --- | --- |
| Isolated venv + `pip install -e ".[dev]"` | success | `../evidence/test-logs/install.log` |
| `ruff check packages/python/src tests` | All checks passed | `../evidence/test-logs/ruff-check.log` |
| `ruff format --check ...` | 40 files already formatted | `../evidence/test-logs/ruff-format.log` |
| `pytest tests/unit` on baseline `8578597` | **3 passed** | `../evidence/junit-skeleton-8578597.xml`, `test-logs/pytest-skeleton.log` |
| `pytest tests/unit` on tree that included expert-management (supplementary) | **26 passed** | `../evidence/junit-results.xml`, `test-logs/pytest.log` |
| `python -m build` (supplementary tree) | sdist + wheel | `../evidence/test-logs/build.log` |

Environment: Windows, Python 3.12.10, throwaway venv under `%TEMP%\p00venv`
(outside the repo). Host site-packages were not modified as a permanent install.

FR-00-01 acceptance for the skeleton uses the **3-test** baseline run. The
26-test run only shows the stacked product branch also installs cleanly; it is
not required for skeleton PASS.

## 3. Commands to reproduce (skeleton)

```bash
git checkout 8578597944098191193e0d413ad6abe8e3e15956
python -m venv .venv
# Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
ruff check packages/python/src tests
ruff format --check packages/python/src tests
python -m pytest tests/unit
python -m build
```
