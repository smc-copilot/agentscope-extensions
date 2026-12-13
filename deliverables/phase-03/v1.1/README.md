# PRD-03 V1.1 resource assembly

Branch: `feat/phase3-resource-assembly`

Local checks cover the extension's own plan, catalog, and assembly behavior. They do not call WeKnora, a live MCP server, a native sandbox, or the four business skills.

## Local

| ID | Result |
| --- | --- |
| AT-03-01 | Activation requires a current validation snapshot. A failed or stale precheck does not replace the active revision. |
| AT-03-02 | A second save that omits the current draft revision returns 409. Duplicate refs and missing dependencies are reported on the item. |
| AT-03-10 | The first preparation locks the revision on that session. A later activation is used only by a new session. |
| AT-03-13 | The observed skill digest is hashed from uploaded file bytes. It is not copied from the plan digest. A skill upload does not write `knowledge:read`. |
| AT-03-14 | An optional runtime item that needs an image or mount is `DEGRADED` with `RUNTIME_PRECREATE_UNSUPPORTED`. Required knowledge without a provider is `FAILED` with `KNOWLEDGE_UNAVAILABLE`. |
| AT-03-15 | Retry prepares the locked revision again and does not call chat. |
| AT-03-19 | Assembly detail stores the expected plan digest, the observed digest, and the failure reason. Retry is preparation only. |
| AT-03-21 | An expert with no plan is ready with no assembly. A plan that exists but has no active revision fails preparation. |

## Blocked on site

| ID | Why |
| --- | --- |
| AT-03-03 | Needs two real employee sessions and native preparation logs. |
| AT-03-04 | The four business skills, versions, and live execution are not available here. |
| AT-03-05 | Read-only rule, script, and data assets need the site packages. |
| AT-03-06 | Real MCP employee attribution is not configured. |
| AT-03-07 | WeKnora collections P/Q/Z are not configured. |
| AT-03-08 | Combined internal and public task needs WeKnora and MCP. |
| AT-03-09 | Restricted content for employee B needs WeKnora. |
| AT-03-11 | Revocation against a live session cache is not exercised here. |
| AT-03-12 | The 100-call multi-instance latency check is a site run. |
| AT-03-16 | Process restart and scoped cleanup need the deployed service. |
| AT-03-17 | Image, lockfile, and egress evidence need a sandbox. |
| AT-03-18 | Credential and private-content scanning needs the site logs. |
| AT-03-20 | A1/A2/B1 sandbox isolation and Hindsight are not observable from this checkout. |

```text
python -m ruff check packages/python/src tests scripts
python -m pytest tests/unit -q
python scripts/check_openapi.py
```
