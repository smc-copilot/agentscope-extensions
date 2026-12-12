# Configuration template (`ASEXT_*`) — Phase 02

Inherits Phase 01 expert settings; additions for authz / Redis / storage.

```bash
# --- Core ---
ASEXT_ENV=development                    # production forbids mock auth
ASEXT_AUTH_MODE=mock                     # mock | forwarded
ASEXT_IDENTITY_FORWARD_SECRET=           # required non-placeholder in production+forwarded
ASEXT_MOCK_JWT_SECRET=phase1-dev-mock-secret-change-me-32b

# --- Storage ---
ASEXT_STORAGE_BACKEND=sqlite             # sqlite | postgresql (PG runtime optional)
ASEXT_SQLITE_PATH=.data/experts.db
ASEXT_DATABASE_URL=                      # postgresql://... when wired
ASEXT_REDIS_URL=                         # redis://host:6379/0 for auth epoch mirror

# --- AgentScope adapter (Phase 1) ---
ASEXT_AGENTSCOPE_BASE_URL=https://192.168.99.69:18081
ASEXT_AGENTSCOPE_IDENTITY_MODE=gateway_service_account   # or forward_subject
ASEXT_AGENTSCOPE_BASIC_USER=admin
ASEXT_AGENTSCOPE_BASIC_PASSWORD=         # secret — env only
ASEXT_AGENTSCOPE_TLS_VERIFY=false
ASEXT_AGENTSCOPE_ORIGIN=https://192.168.99.69:18081

ASEXT_NATIVE_UI_BASE_URL=https://192.168.99.69:18081
ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE=/chat/{agent_id}
ASEXT_CORS_ORIGINS=["http://127.0.0.1:5173"]
```

## Phase 02 integration harness (remote 192.168.99.69)

```bash
ASEXT_IT_SSH_HOST=192.168.99.69
ASEXT_IT_SSH_USER=smc
ASEXT_IT_SSH_PASSWORD=                 # secret

# After compose up (unique project name under /tmp/asext-p2-*):
ASEXT_IT_P2_API_A=http://192.168.99.69:19090
ASEXT_IT_P2_API_B=http://192.168.99.69:19091
ASEXT_IT_P2_REVOKE_ROUNDS=100
```

Harness env inside compose (`tests/integration/phase02/compose.yaml`): shared `ASEXT_SQLITE_PATH=/data/experts.db`, `ASEXT_REDIS_URL=redis://redis:6379/0`, `ASEXT_AUTH_MODE=mock`.

## Console

Build with API base pointing at Extension (Vite env per `packages/console` README). Mock login uses `/api/v1/auth/mock-token` in development only.