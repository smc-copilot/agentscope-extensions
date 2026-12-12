# Multi-instance coherence report

## Architecture under test

Two Uvicorn processes (`api-a`, `api-b`) share:

- One SQLite database file (WAL serialized via `ConnectionGuard`)
- One Redis for version mirrors

Grant/revoke executed on **instance A**; authorization reads on **A and B**.

## Scenarios

| Scenario | Result |
| --- | --- |
| Post-grant invoke ALLOW on both instances | PASS (within revoke SLA loop) |
| Post-revoke invoke DENY/REVOKED on both ≤1s | PASS (100 rounds) |
| Concurrent unrelated grants | Covered indirectly via per-round isolation |
| Split-brain without Redis | Not exercised (Redis required in harness) |

## Observations

- Version bumps visible through shared SQLite even if Redis publish fails (DB is source of truth).
- Redis accelerates cross-process visibility; SLA test used both stores.

## Formal acceptance

Synthetic mock tokens only — complements but does not replace G-02-01/02 live multi-employee proof.