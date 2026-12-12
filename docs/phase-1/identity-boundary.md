# Phase 1 identity boundary

## Product correction

Phase 1 delivers **enterprise Expert management**. It does **not** build a
second identity stack (Casdoor OIDC, JWKS, login UI) inside the Extension.

```
User → Casdoor → AgentScope native identity → trusted principal
                                              ↓
                                    Expert Console / Extension API
                                              ↓
                                    Expert CRUD authz (roles)
```

## What Extension verifies

| Check | How |
| --- | --- |
| Trusted identity present | `forwarded`: proof secret + subject headers; `mock`: Bearer |
| Expert management role | `platform_admin` or `expert_developer` |
| Spoof resistance | Reject client `X-User-ID` that differs from verified subject |

## What Extension does not own

- Casdoor login / OIDC callback
- JWT signature verification against Casdoor JWKS
- Login pages for production SSO

Those remain AgentScope native identity integration.

## Integration checklist (verify, do not re-implement)

1. Does the deployed AgentScope already complete Casdoor integration?
2. How is the authenticated result passed to the Extension?
3. How does the Extension obtain trusted subject and roles?

Until (1)–(3) are confirmed in the deployment, treat the handshake as
**integration verification pending**. The Extension contract is documented at
`GET /api/v1/auth/identity-contract` and implemented as `ASEXT_AUTH_MODE=forwarded`.
