# Known issues / limitations

1. **T1-03 BLOCKED** — No Casdoor / identity forwarder into Extension on the deploy. Live auth uses mock; forwarded mode is unit-tested only.
2. **S1-04 LIMITATION** — Public nginx entry maps every call to Basic user `admin`. Per-user Agent visibility needs `forward_subject` against the private API (not exposed).
3. **S1-15 / T1-04 LIMITATION** — Only `admin` exists in htpasswd; employee-account UI gate cannot be proven live.
4. **S1-17 OPEN** — Proposed CI workflow cannot be applied without `workflow` OAuth scope.
5. **Create not idempotent** — Retry after failure may create a duplicate Agent; check list + `orphan_agents`.
6. **TLS verify off** for self-signed cert in this deploy; prefer CA bundle when available.
