# Hindsight namespace design (WP-02-H)

**Status: BLOCKED** — no deployable Hindsight interface in-repo or on the
Phase-2 harness host. See `baseline-change-request-wp02-h.md`.

## Intended model (when unblocked)

- Namespace key: `employee_id` (runtime subject from AgentScope).
- Extension enforces: read/write/search only within caller namespace.
- Revoke / expire: subsequent memory access Fail-Closed with audit.
- A/B employees must not cross-read.

## Current evidence

None. No client, URL, auth, or namespace API to integrate.
