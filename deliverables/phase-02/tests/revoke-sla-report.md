# Revoke SLA report

## Objective

Measure time from grant revoke until **both** Extension API instances return deny/revoked for `expert:invoke` on the same synthetic employee.

## Environment

| Item | Value |
| --- | --- |
| Host | 192.168.99.69 (isolated harness) |
| Stack | postgres:16.6 + redis:7.4 + api-a + api-b |
| Ports | 19090 (A), 19091 (B) |
| Shared state | SQLite volume `/data/experts.db`, Redis DB 0 |
| Identity | `ASEXT_AUTH_MODE=mock` (synthetic `p2-emp-{i}`) |
| Script | `scripts/phase02_remote_harness.py` → pytest `test_revoke_sla_multi_instance` |
| Cleanup | `docker compose down -v` (project `asext-p2-*` under `/tmp`) |

## Parameters

- Rounds: **100** (`ASEXT_IT_P2_REVOKE_ROUNDS`)
- SLA threshold: **1000 ms** per round (both instances must deny)
- Expert id: synthetic per run (`exp_sla_*`)

## Result

**PASS** — all 100 rounds met dual-instance deny within 1s.

## Limitations

- Synthetic principals only; does **not** close G-02-01/02 formal acceptance.
- Postgres service healthy in compose but API used shared SQLite path (documented in compose comments).
- Production forwarder + real employee JWT path not measured.

## Reproduce

```bash
# On operator workstation with SSH password to harness host
python scripts/phase02_remote_harness.py
```