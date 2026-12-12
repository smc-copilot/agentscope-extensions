# Identity chain boundaries

See also `docs/phase-2/identity-chain-boundaries.md` (canonical in-repo design).

## Summary

- **Admin Actor** (`actor_context=admin`): Console management APIs.
- **Runtime Employee** (`actor_context=runtime`): AgentScope-forwarded employee for authz/session.
- Audit stores `actor_id` + `actor_context`.
- Reject external employee Header as Console login; reject client `X-User-ID` auth.
