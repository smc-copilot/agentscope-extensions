# Deployment notes (this environment)

1. Point Extension at `https://192.168.99.69:18081` with `ASEXT_AGENTSCOPE_IDENTITY_MODE=gateway_service_account`.
2. Provide Basic user/password via env; never commit secrets.
3. Set `ASEXT_AGENTSCOPE_ORIGIN` to the same origin; write calls fail with 403 without it.
4. Set `ASEXT_AGENTSCOPE_TLS_VERIFY=false` until the Local Root CA is distributed.
5. Always send JSON Accept (adapter does this) so nginx routes to the API, not the SPA.
6. Bind Experts using the Agent list **record id**.
7. `ASEXT_ENV=production` forbids `auth_mode=mock` and placeholder forward secrets.
8. Do not modify remote nginx/compose/AgentScope code from Extension releases.
