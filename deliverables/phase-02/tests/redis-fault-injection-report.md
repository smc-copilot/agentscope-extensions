# Redis / authority fault injection (FR-02-09 / G-02-06)

## Engineering evidence

| Scenario | Expected | Status |
| --- | --- | --- |
| Multi-instance revoke (synthetic principals, 100 rounds) | Both APIs deny ≤1s | **PASS (engineering)** |
| Redis unavailable → Fail-Closed | No ALLOW on uncertainty | Unit/epoch design; limited live injection |
| Redis key loss / flush | Rebuild or DENY | Documented rebuild path; live flush not fully scripted this round |
| PostgreSQL authority unavailable | DENY protected ops | Code path Fail-Closed; live interrupt limited |

## Formal acceptance

Synthetic identity + isolated compose **does not** replace G-02-01/03 multi-employee formal SLA.
Mark formal revoke/isolation acceptance **BLOCKED** until real identity gates clear.
