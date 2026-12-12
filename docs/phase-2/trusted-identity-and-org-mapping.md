# Trusted identity and org mapping (WP-02-0 / V1.1)

Supersedes the V1.0 single-chain note. See also:

- `identity-chain-boundaries.md`
- `employee-subject-mapping.md`
- `status-matrix-v1.1.md`

## Contract

| Field | Source (forwarded) | Required |
| --- | --- | --- |
| `subject` | `X-AS-User-Subject` | yes |
| `roles` | `X-AS-User-Roles` | yes for authz |
| `display_name` | `X-AS-User-Name` | no |
| `dept_id` | `X-AS-User-Dept` or mapping table | for dept grants |
| `actor_context` | `X-AS-Actor-Context` (`admin`\|`runtime`) | yes for protected APIs |
| proof | `X-AS-Identity-Proof` | forwarded mode |

Client `X-User-ID` never authenticates. Console must not use external employee
Header as management login.

## Org mapping

Until G-02-04 org source is confirmed: maintain `department`,
`employee_identity`, `role_binding` in Extension — no invented Casdoor tree sync.
