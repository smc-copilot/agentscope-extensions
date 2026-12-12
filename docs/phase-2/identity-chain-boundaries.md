# Identity chain boundaries (PRD-02 V1.1)

## Two chains

| Chain | Actor | Entry | Header / claim | Used for |
| --- | --- | --- | --- | --- |
| Admin | Admin Actor | Expert Console / trusted mgmt entry | `X-AS-Actor-Context: admin` | Grants, approve/reject, session revoke, workspace binding query, Console UI |
| Runtime | Runtime Employee | External Agent → AgentScope → Extension | `X-AS-Actor-Context: runtime` | `authz/check`, session bind/continue, invoke decisions |

Same enterprise person may map to both; **source and purpose stay separate** in audit (`actor_id` + `actor_context`).

## Rejected

- Client `X-User-ID` as authentication
- External employee Header as Console login
- One undifferentiated `user_id` for both admin and runtime APIs

## Mock defaults

- Management / approver / auditor roles → `admin`
- Employee-only → `runtime`
- Console always sends `X-AS-Actor-Context: admin` and rejects runtime-only tokens at login
