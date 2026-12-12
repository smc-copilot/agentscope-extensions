# SUPERSEDED by PRD-00 V1.1 closeout

This directory was produced against **PRD-00 V1.0** (historical Adapter audit +
older identity wording).

**Authoritative Phase 0 pack:** `deliverables/phase-00/` (PRD-00 **V1.1**).

## What to stop using as gates

| V1.0 path | Reason |
| --- | --- |
| `adapter/*` (43 modules / 1029 tests / P0–P3) | V1.1 deletes unverified historical Adapter assumptions |
| Acceptance IDs P00-03…P00-06 “adapter location/migration” | Replaced by V1.1 IDs (auth integration + identity contract) |
| Text saying Extension must verify Casdoor JWT | Contradicts V1.1; Extension **consumes** trusted principal |

Reusable technical facts (Agent route inventory, KI-01…04, version pins) were
**re-stated and corrected** under `deliverables/phase-00/`. Prefer those files.
