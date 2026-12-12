# AT-03 acceptance matrix

| ID | Scenario | Result | Notes |
| --- | --- | --- | --- |
| AT-03-01 | Admin configure + validate | ENG | Console + API |
| AT-03-02 | Draft conflict / missing required | ENG | `test_resource_plan.py` |
| AT-03-03 | A/B auto assembly | BLOCKED | Needs two live employees |
| AT-03-04 | Four Skills industry analyst | BLOCKED | `industry-analyst.blocked.md` |
| AT-03-05 | RO assets + session write | BLOCKED | runsc |
| AT-03-06 | MCP tool invoke + deny | ENG | `test_mcp_proxy_access.py` |
| AT-03-07 | WeKnora P/Q/Z | BLOCKED | Fake only |
| AT-03-08 | A combined internal + public | BLOCKED | |
| AT-03-09 | B permission stop / public-only | BLOCKED | |
| AT-03-10 | Old vs new session revision | ENG | Unit assembly reuse |
| AT-03-11 | Revoke resource on old session | BLOCKED | |
| AT-03-12 | Revoke expert 100× 1s | ENG | Reuse Phase 2 report |
| AT-03-13 | Required fail blocks execute | ENG | `test_assembly.py` hook |
| AT-03-14 | Optional degrade | ENG | DEGRADED state |
| AT-03-15 | Concurrent first request | ENG | `test_assembly.py` |
| AT-03-16 | Restart resume | BLOCKED | |
| AT-03-17 | Image digest / no runtime pip | BLOCKED | |
| AT-03-18 | Secrets not in plan/logs | ENG | cred resolver design |
| AT-03-19 | Trace assembly in admin UI | ENG | assemblies list |
| AT-03-20 | Workspace isolation | BLOCKED | runsc |
| AT-03-21 | No-plan expert still invokes | ENG | empty plan → READY |