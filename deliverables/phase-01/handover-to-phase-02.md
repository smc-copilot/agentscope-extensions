# Handover to Phase 02

Phase 01 delivers the Expert management platform. Phase 02 should pick up:

- Employee/department RBAC, subscriptions, Redis `auth_epoch`.
- Session / Workspace isolation for multi-tenant use.
- If Casdoor is introduced at the AgentScope edge, wire `auth_mode=forwarded` live (unblocks T1-03) without adding OIDC to Extension.
- Optional: deploy Extension beside AgentScope so `forward_subject` can prove per-user Agent visibility.
- Apply proposed CI workflow when a `workflow`-scoped token is available.
- Provision a non-admin Basic (or Casdoor) account to close S1-15.

Octop employee invocation remains stage 4A.
