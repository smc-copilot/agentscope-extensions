# PRD-02 V1.2 handover

Branch: `feat/phase2-expert-access-runtime`  
Review base: `cff15d2`  
Native lock: `2a736ad65c8be91f59717bb6093af0d8f7633a98` (read-only)

## What landed

- Native browser calls join `/native-api` without dropping a leading-slash path (`joinApiPath`).
- Authorization page can search the directory, create discover/invoke grants, check effective access, and preview revoke.
- Subscription approval takes a scope, comment, and expiry. Approver-only identities use `/approvals` and do not open the expert editor.
- Decision: a valid deny wins; revoking one grant does not erase another subject's remaining allow. Draft experts cannot be invoked.
- PostgreSQL is required when `storage_backend=postgresql` and does not fall back to SQLite. Redis epoch publishing is fail-closed only when `require_redis_epoch=true`.
- Employee native ids come from `employee_native_mapping` or a verified forward header. Session ownership read-back is on when `verify_native_session_owner=true`.
- Hindsight client errors with `HINDSIGHT_UNAVAILABLE` when unconfigured.

## Commands

```text
python -m pytest tests/unit -q
python scripts/check_openapi.py
powershell -File scripts/verify-phase2.ps1
python scripts/verify_phase2_site.py --preflight
```

External client (no in-process Principal): `scripts/runtime_invocation_client.py` with `ASEXT_IDENTITY_FORWARD_SECRET` and `ASEXT_USER_SUBJECT`.

## S2-01–13

| ID | Development | Site |
| --- | --- | --- |
| S2-01 | mapping missing is rejected in unit tests | BLOCKED until a verified directory is connected |
| S2-02 | decision matrix unit tests | BLOCKED |
| S2-03 | subscription scope and cancel race unit tests | BLOCKED |
| S2-04 | invocation idempotency and active-expert gate | BLOCKED (no live model) |
| S2-05 | session message `request_id` | BLOCKED |
| S2-06 | separate employee principals in unit fixtures | BLOCKED |
| S2-07 | not claimed | BLOCKED (no sandbox evidence) |
| S2-08 | ownership mismatch when verification flag is on | BLOCKED |
| S2-09 | revoke leaves the other subject's allow | BLOCKED |
| S2-10 | not run as 100 live rounds here | BLOCKED |
| S2-11 | Redis fail-closed covered when the flag is on | BLOCKED |
| S2-12 | missing Hindsight URL fails closed | BLOCKED |
| S2-13 | governance UI and OpenAPI updated | BLOCKED until the site serves this build |

Historical `deliverables/phase-02/` reports are unchanged.
