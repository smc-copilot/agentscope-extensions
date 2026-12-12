# Redis fault injection report

## Scope

Validate fail-closed behavior when Redis epoch checks are unavailable or ambiguous.

## What was run (0.5.0)

| Case | Method | Result |
| --- | --- | --- |
| Redis client `None` | Unit session/epoch paths | `indeterminate` → continuation denied when Redis expected |
| Redis `GET` exception | `AuthEpochService.check_versions` logs + returns `indeterminate` | PASS (unit-level) |
| Live `redis-cli DEBUG segfault` / kill -9 during revoke SLA | **Not executed** | LIMITED |

## Gap

Remote harness depended on healthy Redis for SLA proof; deliberate Redis partition was **not** part of the automated 100-round run to avoid false negatives on the primary SLA metric.

## Recommendation (Phase 03 or gate re-run)

1. Add integration test: revoke with Redis stopped mid-flight → expect deny on authorize within fail-closed policy.
2. Chaos: single-node Redis restart during concurrent grants on api-a/api-b.

## Verdict

**LIMITED** — design and unit coverage only; no chaos evidence in closeout run.