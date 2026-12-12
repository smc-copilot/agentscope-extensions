# Handover to Phase 03

## Delivered (0.5.0)

- Authorization domain: grants, subscriptions, decisions, audit, revoke barriers.
- Redis-backed auth epoch + multi-instance SLA evidence (synthetic).
- Session/workspace binding with continuous authz checks.
- Console pages: catalog, subscriptions, authorizations.
- OpenAPI `authorization-api-v1.yaml` merged (34 operations).

## Close formal acceptance before marketing “enterprise ready”

| Priority | Gate | Action |
| --- | --- | --- |
| P0 | G-02-01 | Live forwarder + header cleanup on 192.168.99.69 |
| P0 | G-02-02 | Two employee accounts through edge |
| P0 | G-02-06 | Pick org source (Casdoor claims vs HR API) and sync strategy |
| P1 | G-02-03 | Non-admin native UI rejection capture |
| P1 | G-02-04 | Apply CI workflow with workflow-scoped token |
| P1 | G-02-05 | `forward_subject` beside private AgentScope API |
| P2 | runsc | Install sandbox runtime; wire `runtime_ref` launcher |

## Suggested Phase 03 themes

- PostgreSQL production backend + migration tool.
- Redis chaos / API restart session recovery integration tests.
- Employee invocation / Octop stage 4A (per product roadmap).
- WP-02-H Hindsight — only after explicit approval.

## Artifacts to reuse

- `docs/phase-2/decision-matrix.md` (frozen rules)
- `deliverables/phase-02/evidence/acceptance_manifest.json`
- Remote harness scripts under `scripts/phase02_remote_*.py`

## Branch hygiene

- Feature branch: `feature/phase-2-authz-isolation`
- Merge to `main` after owner sign-off on limitations list in `known-issues.md`.