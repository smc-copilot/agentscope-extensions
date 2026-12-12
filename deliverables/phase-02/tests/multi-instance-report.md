# Multi-instance report

| Item | Value |
| --- | --- |
| Host | 192.168.99.69 (isolated `asext-p2-*` only) |
| Services | postgres, redis, api-a (:19090), api-b (:19091) |
| Revoke rounds | 100 |
| Result | Engineering **PASS** (`revoke_sla_exit=0`) |
| Identity | Synthetic mock (`actor_context` admin/runtime) |
| Cleanup | `compose down -v` + `/tmp/asext-p2-*` CLEAN |

Production AgentScope / nginx **untouched**.
