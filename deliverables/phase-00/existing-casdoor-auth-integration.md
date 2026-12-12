# Existing Casdoor / AgentScope auth integration (FR-00-05)

- Date: 2026-12-12
- Scope: **verify existing integration only — do not implement Casdoor in Extension**
- AgentScope tree: `64e1ac65338a71e6f115461d03938d3eca522dbf`

## Search result (source fact)

| Check | Result |
| --- | --- |
| Casdoor OIDC login entry in AgentScope tree | **Not found** |
| JWT / JWKS verifier middleware in AgentScope app | **Not found** |
| HTTP auth dependency on routes | **0** Bearer/OAuth2 Security schemes |
| Identity mechanism in use | `X-User-ID` header via `get_current_user_id` |

Primary source (`src/agentscope/app/deps.py`):

> Temporary header-based identity; will be replaced by JWT auth.

`create_app(..., extra_middlewares=...)` is the documented hook for attaching
real auth **without** patching core (`extension-points` prior audit).

Fork baseline file count for path name `casdoor`: **0** (prior
`audit/phase-00/repository/agentscope-fork-baseline.md`).

## Claimed deployment integration

No production/staging Casdoor config, gateway config, or live SSO test was
available to this closeout agent. Therefore:

| Question | Status |
| --- | --- |
| Does deployed AgentScope already complete Casdoor? | **UNKNOWN / env gap** |
| Where is JWT verified (`iss`/`aud`/`exp`/`nbf`/signature)? | **Not in audited AgentScope source** — must be gateway or unlocated deploy layer |
| Do native Web UI and API share one auth chain? | **Unverified in deploy**; source UI has no Casdoor client found in this pass |
| Unauthenticated employee access to native UI | Source has **no** HTTP auth; exposure depends entirely on network/gateway |

## Decision (V1.1 aligned)

1. Report environment gap honestly: **Casdoor is not implemented in AgentScope
   core source under audit.**
2. **Do not** build OIDC/JWKS inside Expert Console / Expert API.
3. Extension production path is `ASEXT_AUTH_MODE=forwarded`: consume a principal
   already established by AgentScope **or** an approved gateway, proven by
   `X-AS-Identity-Proof`.
4. Until deploy owners document the real forwarder, treat live SSO as
   **BLOCKED for integration acceptance**, not as an Extension coding task.

## Evidence class

- Source fact: AgentScope `deps.py`, agent router Depends, greps for casdoor/oidc/jwks
- User/deploy claim: none attached this closeout
- Runtime verification: not performed
