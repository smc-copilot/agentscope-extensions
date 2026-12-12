# Implementation matrix (S1-01 … S1-17)

| ID | Requirement | Evidence | Status |
| --- | --- | --- | --- |
| S1-01 | Expert API + Console for managers | `api/`, `packages/console` | PASS |
| S1-02 | Role gate platform_admin / expert_developer | `test_auth.py`, IT scenario D | PASS |
| S1-03 | Create expert + native Agent | IT scenario A | PASS |
| S1-04 | Bind visible Agent (record id) | IT scenario B; per-user via nginx = LIMITATION | PASS_WITH_LIMITATIONS |
| S1-05 | List/search/filters | Console + `list_experts` | PASS |
| S1-06 | Detail health + debug_url | IT A; tri-state unit tests | PASS |
| S1-07 | Edit metadata / taxonomy | IT scenario C | PASS |
| S1-08 | Soft archive; Agent retained | IT C | PASS |
| S1-09 | Taxonomy CRUD + 409 referenced | unit `test_taxonomy_crud` | PASS |
| S1-10 | Native UI jump | IT A HTTP SPA 200; browser click optional | PASS (HTTP) |
| S1-11 | Upstream fault UNKNOWN / 502 | IT E + unit UNKNOWN | PASS |
| S1-12–14 | Identity mock / spoof reject | unit + IT D | PASS |
| S1-15 | Employee native UI gate | only admin exists | LIMITATION |
| S1-16 | OpenAPI contract | `check_openapi.py` + unit | PASS |
| S1-17 | CI Console + OpenAPI | proposed workflow only | OPEN |
| T1-03 | Live Casdoor forwarder | no Casdoor on deploy | BLOCKED |
| T1-04 | Employee Basic account | not provisioned | BLOCKED / LIMITATION |
