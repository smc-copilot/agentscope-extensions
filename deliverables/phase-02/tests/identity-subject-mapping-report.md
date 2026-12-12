# Identity subject mapping report (V1.1)

| Gate | Status | Notes |
| --- | --- | --- |
| G-02-01 External Agent protocol evidence | BLOCKED | Contract documented; no live Octop/Hermes proof |
| G-02-02 Console Admin Actor independent | PARTIAL | Code: `actor_context=admin`, Console header forced; live mgmt IdP TBD |
| G-02-03 Two employees + depts | BLOCKED | nginx Basic `admin` only at edge |
| G-02-04 Org source | BLOCKED | Mapping tables only |
| G-02-05 Basic SA ≠ employee | DOCUMENTED | Gateway SA must not be claimed as employee isolation |

Unit: `tests/unit/test_actor_context.py` covers admin/runtime API split.
