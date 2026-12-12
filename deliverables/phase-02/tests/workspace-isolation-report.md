# Workspace isolation report (G-02-07 / G-02-08)

**Verdict: BLOCKED**

## G-02-07 — Workspace ID vs PER_SESSION

| Step | Result |
| --- | --- |
| AgentScope v2.0.13 public Workspace API probe in isolated harness | NOT RUN safely |
| Explicit client `workspace_id` bypass of `PER_SESSION` | **UNVERIFIED** |
| Cross-employee writable dir reuse | **UNVERIFIED** |

Reason: harness host lacks measured sandbox boundary; prior Phase-00 KI-03 remains a risk note, not a Phase-02 pass.

## G-02-08 — runsc / OpenSandbox

| Check | Result |
| --- | --- |
| `runsc` on 192.168.99.69 | **MISSING** |
| OpenSandbox wired in Phase-02 compose | **NO** |
| Process/filesystem isolation evidence | **BLOCKED** |

Do **not** treat Session/Workspace *binding API unit tests* as physical isolation proof.
