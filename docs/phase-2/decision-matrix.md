# Phase 2 authorization decision matrix (frozen)

Date: 2026-12-12  
Status: frozen for WP-02 implementation  
PRD: PRD-02 V1.0

## Roles

| Role | Expert manage | Approve subscriptions | Grant/revoke | Audit read | Discover/invoke via subscription |
| --- | --- | --- | --- | --- | --- |
| `platform_admin` | global | global | global | yes | n/a (admin) |
| `expert_developer` | yes (Phase 1) | **no** | no | no | n/a |
| `expert_admin` | scoped experts | scoped experts | scoped | scoped | n/a |
| `department_admin` | no | dept + delegated experts | dept scope | dept | n/a |
| `expert_owner` | own expert metadata suggest | **suggest only** | no | own expert | n/a |
| `employee` | no | self request only | no | own history | via grant |
| `auditor` | no | no | no | yes | no |

Rules:

- Single-level approval; **no self-approval**.
- Ordinary subscription may grant only `expert:discover` and `expert:invoke`.
- Never elevate to `expert:manage` / `expert:admin` via subscription.
- `expert_developer` retains Phase 1 expert CRUD; does **not** auto-gain approver rights.

## Conflict resolution

1. Default **DENY**.
2. Explicit **DENY** grant wins over any ALLOW.
3. A matching **REVOKED** barrier for the same subject/expert/permission blocks other ALLOW sources until an explicit new grant is created (recommended "block" policy).
4. Natural **expiry** removes only that grant row; other valid ALLOWs remain.
5. Restore always creates a **new** grant id / version; never resurrect old session epochs.
6. Public expert visibility is **off** by default.

## Permissions

| Permission | Meaning |
| --- | --- |
| `expert:discover` | See catalog entry / requestable status |
| `expert:invoke` | Start/continue protected run for the expert |
| `expert:manage` | Expert metadata/taxonomy management (not via subscription) |
| `expert:admin` | Platform governance of grants |

## Decision outcomes

`ALLOW` | `DENY` | `NOT_FOUND` | `EXPIRED` | `REVOKED` | `INDETERMINATE`

`INDETERMINATE` and unavailable authz store/Redis epoch → Fail-Closed **DENY**.

## Identity input (WP-02-0)

- Production: forwarded Principal (`X-AS-*` + proof). Optional dept claim `X-AS-User-Dept`.
- Org/department tree source: **pending**; use mapping tables + test fixtures until confirmed.
- Live Basic `admin` gateway is **not** production RBAC evidence (G-02-01/02).
