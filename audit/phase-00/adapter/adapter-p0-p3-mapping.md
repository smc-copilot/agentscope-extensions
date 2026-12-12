# Adapter P0–P3 mapping (P00-04)

- Date: 2026-12-12
- Requirement: PRD-00 FR-00-04
- Verdict: **NOT_FOUND (closed)**

## 1. Method

PRD-00 requires a row per declared module among the historical 43. No module
list, source tree, or commit was located in:

- `agentscope` @ `64e1ac65`
- `agentscope-extensions` @ `8578597` (`chore/repository-init`)
- `agentscope-extensions` @ `1e7addd` (`feature/expert-management`)

Per FR-00-04 and §13.5: **do not invent placeholder modules to pad the count**.

## 2. Aggregate row

| Field | Value |
| --- | --- |
| Declared set | P0–P3, 43 modules |
| Source path | not found |
| Key symbols / APIs | not found |
| Native API dependencies | unknown |
| Tests | not found |
| Status | `NOT_FOUND` |
| Migrate? | No |

## 3. Code that exists but is out of this mapping

The ExpertBundle / release / evaluation tree on `feature/expert-management`
implements a different capability set (plan-V1.0 "Phase 2" asset governance).
It is inventoried in `adapter-module-inventory.csv` as
`IMPLEMENTED_UNVERIFIED_FOR_PHASE0` and is **not** accepted as a substitute for
the historical 43-module map.

## 4. Count reconciliation

| Claim | Observed |
| --- | --- |
| 43 historical modules | **0** located |
| Skeleton modules on `chore/repository-init` | 1 (`__init__.py`) |
| Product modules on `feature/expert-management` | 32 `.py` files (new code) |

Discrepancy is recorded as-is. No filler rows were created.
