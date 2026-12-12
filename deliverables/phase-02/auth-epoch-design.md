# Auth epoch design

## Purpose

After grant/revoke, all API instances (and active sessions) must observe the same authorization truth within the revoke SLA window. Version counters implement logical epochs without invalidating unrelated grants.

## Version stores

| Store | Key | Bumped when |
| --- | --- | --- |
| `auth_subject_version` | `subject_id` | Grant/revoke affecting subject |
| `auth_expert_version` | `expert_id` | Grant/revoke on expert |

Implementation: `AuthzStore.bump_*` in SQLite (shared DB in harness); PostgreSQL DDL mirrors tables.

## Redis mirror (optional)

`AuthEpochService` (`authz/epoch.py`):

- Keys: `{prefix}:subject:{id}:version`, `{prefix}:expert:{id}:version` (default prefix `authz`).
- On mutate: `publish_versions` writes DB versions then `SET` in Redis.
- On session continue: `check_versions` returns `ok` | `stale` | `indeterminate`.

**Fail-closed**: when Redis is configured on the binding service, only `ok` allows continuation; Redis errors → `indeterminate` → deny.

## Session packing

`SessionBinding.auth_version` packs `(subject_version << 32) | expert_version` (`sessions/binding.py`).

New binding snapshots versions at create time; `authorize` re-checks decision + epoch.

## Evidence

- Unit: epoch publish/check, session authorize after revoke.
- Integration: `tests/integration/phase02/test_revoke_sla.py` — 100 rounds, two API instances, shared SQLite + Redis, **≤1s** dual deny (synthetic employees).

Formal production SLA still BLOCKED on G-02-01/02 (real principals at edge).