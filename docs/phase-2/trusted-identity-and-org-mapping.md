# Trusted identity and org mapping (WP-02-0)

## Contract

Extension consumes a trusted Principal already verified upstream.

| Field | Source (forwarded) | Required |
| --- | --- | --- |
| `subject` | `X-AS-User-Subject` | yes |
| `roles` | `X-AS-User-Roles` (comma list) mapped via Role enum + optional role_binding | yes for authz |
| `display_name` | `X-AS-User-Name` | no |
| `dept_id` | `X-AS-User-Dept` or `employee_identity` / mapping table | required for dept inheritance |
| proof | `X-AS-Identity-Proof` == `ASEXT_IDENTITY_FORWARD_SECRET` | yes in forwarded |

Client `X-User-ID` never authenticates; spoof vs subject → 400.

## Org mapping

Until enterprise org source is confirmed (G-02-06):

- Maintain `department`, `employee_identity`, `role_binding` in Extension PostgreSQL.
- Seed via admin API / fixtures for tests.
- Do **not** invent a full Casdoor directory sync.

## Blockers tracked

| ID | Status |
| --- | --- |
| G-02-01 Casdoor forwarder live | BLOCKED (use mock/forwarded contract tests) |
| G-02-02 nginx Basic admin only | LIMITATION for live employee proof |
| G-02-06 org source | PENDING mapping tables |
