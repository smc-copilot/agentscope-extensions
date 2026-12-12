# Configuration template (`ASEXT_*`)

```bash
ASEXT_ENV=development                    # development | production
ASEXT_AUTH_MODE=mock                     # mock | forwarded (mock forbidden in production)
ASEXT_IDENTITY_FORWARD_SECRET=           # required non-placeholder in production+forwarded
ASEXT_MOCK_JWT_SECRET=

ASEXT_AGENTSCOPE_BASE_URL=https://192.168.99.69:18081
ASEXT_AGENTSCOPE_IDENTITY_MODE=gateway_service_account   # or forward_subject
ASEXT_AGENTSCOPE_BASIC_USER=admin
ASEXT_AGENTSCOPE_BASIC_PASSWORD=         # secret — env only, never commit
ASEXT_AGENTSCOPE_TLS_VERIFY=false        # true | false | /path/to/ca.pem
ASEXT_AGENTSCOPE_ORIGIN=https://192.168.99.69:18081
ASEXT_AGENTSCOPE_TIMEOUT_SECONDS=30

ASEXT_NATIVE_UI_BASE_URL=https://192.168.99.69:18081
ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE=/chat/{agent_id}

ASEXT_SQLITE_PATH=.data/experts.db
ASEXT_CORS_ORIGINS=["http://127.0.0.1:5173"]
```

## Integration test env

```bash
ASEXT_IT_AGENTSCOPE_URL=https://192.168.99.69:18081
ASEXT_IT_AGENTSCOPE_BASIC_USER=admin
ASEXT_IT_AGENTSCOPE_BASIC_PASSWORD=
ASEXT_IT_TLS_VERIFY=false
```
