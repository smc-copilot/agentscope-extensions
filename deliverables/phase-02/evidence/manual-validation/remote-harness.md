# Manual validation — remote Phase 02 harness

## Purpose

Isolated Docker project on **192.168.99.69** without touching production `agentscope-*` containers.

## Procedure (automated entrypoint)

1. `python scripts/phase02_remote_harness.py`
   - SSH as `smc` (`ASEXT_IT_SSH_PASSWORD`)
   - Upload source tarball to `/tmp/asext-p2-<timestamp>/`
   - `docker compose -f tests/integration/phase02/compose.yaml -p <run_id> up -d --build`
   - Wait for healthchecks (postgres, redis)
   - Run pytest `tests/integration/phase02/test_revoke_sla.py` with `ASEXT_IT_P2_API_A/B`
2. On success or failure: `scripts/phase02_remote_cleanup.py` or harness内置 `down -v`

## Ports (default mapping)

| Service | Host port |
| --- | --- |
| api-a | 19090 |
| api-b | 19091 |

## Closeout outcome

- Revoke SLA: **100/100 PASS**
- `runsc` probe: **missing** → workspace sandbox not validated
- Volumes removed after run (`down -v`)

## Smoke (optional manual)

```bash
curl -sk http://192.168.99.69:19090/api/v1/health   # if exposed
# Mint mock token via POST /api/v1/auth/mock-token (development)
```

Production AgentScope URL (`:18081`) was **not** used for this harness.