# Trusted identity and org mapping

Summary of `docs/phase-2/trusted-identity-and-org-mapping.md` plus Phase 02 deliverable status.

## Identity boundary (unchanged from Phase 01)

Extension **does not** implement Casdoor OIDC/JWKS. It consumes a **trusted Principal** already verified by AgentScope or an approved forwarder.

### Forwarded contract (production target)

| Field | Header | Required |
| --- | --- | --- |
| Subject | `X-AS-User-Subject` | yes |
| Roles | `X-AS-User-Roles` (comma-separated) | yes for authz |
| Display name | `X-AS-User-Name` | no |
| Department | `X-AS-User-Dept` | yes for dept inheritance |
| Proof | `X-AS-Identity-Proof` == `ASEXT_IDENTITY_FORWARD_SECRET` | yes |

`X-User-ID` from clients is **not** authenticating. Spoof vs subject → **400**.

`ASEXT_AUTH_MODE=forwarded` + non-placeholder secret required in production.

### Development / harness

- `mock` JWT via `/api/v1/auth/mock-token` (forbidden when `ASEXT_ENV=production`).
- Remote Phase 02 harness uses **mock** on isolated ports 19090/19091.

## Org mapping (interim)

Until G-02-06 confirms enterprise source:

| Table | Role |
| --- | --- |
| `department` | Dept tree (`parent_dept_id`) |
| `employee_identity` | Employee record + `dept_id` |
| `role_binding` | Extra roles bound to employee |

Seed via admin operations or SQL fixtures — **no** full Casdoor directory sync in 0.5.0.

Forwarded `dept_id` on Principal should align with `employee_identity.dept_id` when both present.

## Gate alignment

| Gate | Impact |
| --- | --- |
| G-02-01 | No live forwarder proof |
| G-02-02 | Only gateway Basic `admin` on 192.168.99.69:18081 |
| G-02-05 | Forwarder design documented; AgentScope edge not exercising per-user HTTP principal |
| G-02-06 | Mapping tables only |