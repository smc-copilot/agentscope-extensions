# Known issues / limitations — Phase 02

1. **G-02-01 BLOCKED** — No live Casdoor forwarder; Extension uses mock in harness and dev.
2. **G-02-02 BLOCKED** — Public nginx entry still maps to Basic user `admin` only.
3. **G-02-03 BLOCKED** — Cannot prove non-admin native UI denial (no second account).
4. **G-02-04 BLOCKED** — CI workflow file not pushed; use `docs/phase-1/ci-workflow.proposed.yml` when `workflow` scope available.
5. **G-02-05 BLOCKED** — Per-user `forward_subject` not live at AgentScope edge.
6. **G-02-06 BLOCKED** — Org source unset; manual mapping tables only.
7. **runsc MISSING** — PER_SESSION sandbox isolation not demonstrable on harness host.
8. **PostgreSQL backend** — DDL shipped; runtime default remains SQLite in 0.5.0.
9. **Redis chaos** — Fail-closed covered in unit tests; no live fault injection report.
10. **WP-02-H** — Hindsight deferred; do not enable in production configs.
11. **Revoke SLA** — Synthetic principals; does not substitute formal employee acceptance.
12. **Phase 01 carryover** — TLS verify off for self-signed cert at 192.168.99.69; service-account visibility limitation (S1-04) still applies outside forwarder path.