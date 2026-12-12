# Authorization test matrix (S2 mapping)

| ID | Scenario | Layer | Status | Evidence |
| --- | --- | --- | --- | --- |
| S2-01 | Default deny without grant | unit | PASS | `test_authz_decision.py` |
| S2-02 | Explicit DENY beats ALLOW | unit | PASS | decision tests |
| S2-03 | Revoke barrier blocks re-allow | unit | PASS | `test_authz_service.py` |
| S2-04 | Subscription cannot grant manage/admin | unit | PASS | service tests |
| S2-05 | No self-approval | unit | PASS | subscription routes |
| S2-06 | expert_developer not approver | unit | PASS | role checks |
| S2-07 | Catalog flags requestable/callable | unit | PASS | routes / catalog |
| S2-08 | Grant create/list/revoke API | unit | PASS | `test_authz_routes.py` |
| S2-09 | Authz check endpoint | unit | PASS | routes |
| S2-10 | Session bind → authorize → revoke | unit | PASS | `test_session_binding.py` |
| S2-11 | Epoch stale after revoke | unit | PASS | session + epoch |
| S2-12 | INDETERMINATE fail-closed | unit | PASS | epoch Redis absent/paths |
| S2-13 | OpenAPI ↔ FastAPI paths | unit | PASS | `test_openapi_contract.py` (34 ops) |
| S2-14 | Phase 1 expert CRUD regression | unit | PASS | experts tests in suite |
| S2-20 | Multi-instance revoke ≤1s | integration | PASS | `test_revoke_sla.py` @ harness |
| S2-21 | Redis fault injection | integration | LIMITED | unit indeterminate paths only |
| S2-30 | Real Casdoor forwarder | live | BLOCKED | G-02-01 |
| S2-31 | Two employee identities live | live | BLOCKED | G-02-02 |
| S2-32 | Non-admin native UI | live | BLOCKED | G-02-03 |
| S2-33 | CI workflow green | ci | BLOCKED | G-02-04 |
| S2-34 | runsc workspace isolation | live | BLOCKED | missing runsc |

**Total unit tests executed**: 42 passed (closeout run).