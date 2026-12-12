# Session recovery report

## Intended behavior

| Event | Expected |
| --- | --- |
| Revoke grant while session active | `authorize` fails; epoch `stale` |
| Explicit session revoke | Status revoked; no continuation |
| New grant after barrier | Requires new `grant_id`; new session gets new epoch |
| Process restart | Bindings persist in SQLite; versions restored from DB; Redis republished on next mutate |

## Evidence (0.5.0)

| Case | Layer | Result |
| --- | --- | --- |
| Authorize after revoke | unit (`test_session_binding.py`) | PASS |
| Packed version mismatch | unit | PASS |
| Recover after API restart mid-session | integration | **Not run** |
| Re-bind after Redis flush | integration | **Not run** |

## Gaps

Remote harness did not include deliberate `docker restart api-a` during active session. Recommended for Phase 03 hardening.

## Verdict

**PASS** unit-level continuation rules; **LIMITED** for disaster/recovery scenarios.