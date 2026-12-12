# Employee subject mapping (PRD-02 V1.1)

## Runtime employee

| Field | Source | Notes |
| --- | --- | --- |
| `employee_id` / `subject` | AgentScope-final subject (`X-AS-User-Subject`) | Never client self-asserted |
| `dept_id` | `X-AS-User-Dept` or `employee_identity.dept_id` | Required for dept grants |
| `roles` (enterprise) | `role_binding` + forwarded roles | Extension mapping tables until org source confirmed |
| Proof | `X-AS-Identity-Proof` | Forwarded mode only |

## Admin Actor

| Field | Source | Notes |
| --- | --- | --- |
| `actor_id` | Console trusted principal subject | Stored on grant/approve audit |
| `actor_context` | `admin` | Required on management APIs |
| `approver_id` | Same as actor when approving | No self-approve vs subscription `employee_id` |

## Org source (G-02-04)

**BLOCKED / pending confirmation.** Until confirmed, Extension owns
`department`, `employee_identity`, `role_binding` as mapping caches — not a
full Casdoor directory sync.
