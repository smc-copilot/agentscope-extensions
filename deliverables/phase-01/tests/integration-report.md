# Integration report

- Date: 2026-12-12
- Target: `https://192.168.99.69:18081` (AgentScope v2.0.13 behind nginx Basic)
- Extension mode: `auth_mode=mock`, adapter `gateway_service_account`
- Prefix: `asext-it-<unix_ts>-*`; session teardown deletes matching Agents
- Command: `pytest tests/integration -m integration --junitxml=…`
- Result: **5 passed**

## Notes

- No secrets logged.
- Remote nginx/compose/code were not modified.
- Casdoor forwarder live handshake not available (BLOCKED).
- Employee Basic account not present; S1-15 limited to “no credentials → 401” knowledge from deploy facts.
