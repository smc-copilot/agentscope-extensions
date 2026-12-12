# Subscription lifecycle

## States

| Status | Meaning |
| --- | --- |
| `PENDING` | Awaiting approver; at most one pending per `(employee_id, expert_id)` |
| `APPROVED` | Terminal; creates grant row(s) for discover/invoke |
| `REJECTED` | Terminal; no grant |
| `CANCELLED` | Employee cancelled while pending |

## Flow

```mermaid
stateDiagram-v2
  [*] --> PENDING: employee POST /subscription-requests
  PENDING --> CANCELLED: POST .../cancel
  PENDING --> APPROVED: approver POST .../approve
  PENDING --> REJECTED: approver POST .../reject
  APPROVED --> [*]: grant active (may expire/revoke separately)
```

## Rules

- **Single-level approval** — no chained approvers in v0.5.0.
- **No self-approval** — approver `subject` must differ from request `employee_id`.
- **Approver eligibility** — `platform_admin`, scoped `expert_admin`, or `department_admin` per decision matrix (enforced in service).
- **Granted permissions** — approval creates `expert_grant` with `expert:discover` and/or `expert:invoke` only.
- **Revoke** — `DELETE /grants/{grant_id}` sets barrier + bumps auth versions (and Redis if configured).

## API touchpoints

- `GET/POST /api/v1/subscription-requests`
- `POST /api/v1/subscription-requests/{id}/cancel|approve|reject`
- `GET /api/v1/experts/catalog` — `requestable` / `callable` flags from decisions
- `GET /api/v1/authz/experts/{expert_id}` — discover + invoke summary

Audit rows recorded in `authorization_audit` on mutating operations.