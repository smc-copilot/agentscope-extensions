# Deployment notes — Phase 02 (0.5.0)

## Minimal Extension API

```bash
cd agentscope-extensions
pip install -e ".[dev,enterprise]"
export ASEXT_ENV=development
export ASEXT_AUTH_MODE=mock
export ASEXT_REDIS_URL=redis://127.0.0.1:6379/0   # recommended for multi-worker
python -m uvicorn agentscope_extensions.api.app:create_app --factory --host 0.0.0.0 --port 8080
```

Production: `ASEXT_ENV=production`, `ASEXT_AUTH_MODE=forwarded`, strong `ASEXT_IDENTITY_FORWARD_SECRET`, mock forbidden.

## Multi-instance

- Share one SQLite path **or** PostgreSQL URL (when enabled).
- Configure **same** `ASEXT_REDIS_URL` on all instances for epoch mirror.
- Put reverse proxy sticky sessions only for Console static assets; API is stateless except DB/Redis.

## Console

```bash
cd packages/console
npm ci && npm run build
# Serve dist/ behind same origin or set Vite API base to Extension URL
```

## Isolated Phase 02 harness (lab)

See `tests/integration/phase02/compose.yaml` — unique compose project name, **never** mount production AgentScope data.

Remote driver: `scripts/phase02_remote_harness.py` (requires SSH to 192.168.99.69).

## AgentScope edge (production target)

1. Deploy approved forwarder stripping client identity headers.
2. Inject `X-AS-User-*` + proof secret matching Extension.
3. Switch Extension to `forwarded` mode.
4. Provision ≥2 employee identities (G-02-02) and non-admin UI test user (G-02-03).

## Version pin

- Package: **0.5.0**
- Upstream AgentScope candidate: **v2.0.13**