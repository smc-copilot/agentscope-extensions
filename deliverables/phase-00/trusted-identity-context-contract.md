# Trusted identity context contract (FR-00-06)

- Date: 2026-12-12
- Extension HEAD: `ceddf68` (+ this closeout commit)
- Implementation: `auth/deps.py`, `config.py`, `GET /api/v1/auth/identity-contract`

## Trust model

```
Browser/Client
    │  (must not be trusted for X-User-ID alone)
    ▼
AgentScope native identity OR approved gateway
    │  verifies Casdoor/JWT when that integration exists
    │  forwards subject/roles + proof
    ▼
Extension Expert API (ASEXT_AUTH_MODE=forwarded)
    │  checks proof secret + subject
    │  Expert RBAC (platform_admin | expert_developer)
    ▼
Expert CRUD / taxonomy
    │
    ▼
AgentScope HTTP adapter (server-side X-User-ID = verified subject)
```

## Production headers (`forwarded`)

| Header | Required | Meaning |
| --- | --- | --- |
| `X-AS-Identity-Proof` | yes | Shared secret (`ASEXT_IDENTITY_FORWARD_SECRET`) |
| `X-AS-User-Subject` | yes | Verified user id / `sub` |
| `X-AS-User-Roles` | optional | Comma-separated roles |
| `X-AS-User-Name` | optional | Display name |
| `X-User-ID` | optional | If present must **equal** subject; else **400** |

Missing/invalid proof or subject → **401**.  
Role lacking Expert manage permission → **403**.

## Mock boundary (`mock`)

- Local/unit only (`ASEXT_AUTH_MODE=mock`).
- Bearer HS256 minted by Extension `MockJwtVerifier` / `POST /api/v1/auth/mock-token`.
- **Not** a Casdoor substitute; must not be used as production SSO proof.

## Gateway responsibilities (outside Extension)

1. Authenticate the user (Casdoor/OIDC/JWT) when that stack exists.
2. Strip client-forged `X-AS-*` / untrusted identity headers at the edge.
3. Inject proof + subject + roles only from the trusted forwarder.
4. Keep AgentScope management ports off the public internet.

## Contract tests (L3)

| Case | File |
| --- | --- |
| Forwarded happy path + role gate | `tests/unit/test_auth.py::test_forwarded_identity_from_agentscope` |
| Spoofed `X-User-ID` rejected | same + mock path tests |
| Employee 403 on experts | `test_employee_cannot_list_experts` |
| Identity contract document endpoint | `test_identity_contract_documents_boundary` |

## Non-goals

- No JWKS fetch, no OIDC callback, no second user directory in Extension.
