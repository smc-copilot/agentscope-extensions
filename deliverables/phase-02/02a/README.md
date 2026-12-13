# PRD-02A platform members

Base: `main@b9f518c`. Branch: `feat/phase2-platform-members`.

## Local

| ID | Result |
| --- | --- |
| UM-02 repeat open | one member, second POST 200; different intent 409 |
| UM-03 delegation | developer scope is owner or active delegation when `ASEXT_MEMBER_GATE=on` |
| UM-05 last admin | suspending the only platform admin returns `LAST_ADMIN` |
| UM-05 developer | expert developer cannot open members |
| UM-07 suspend | suspended member invoke is `MEMBER_SUSPENDED`; another member is not blocked |
| UM-08 me | `/auth/me` returns `member_status`, `platform_roles`, `mapping_status` |

Gate default remains `off`, so existing header-role tests stay valid.

## Site

UM-01, UM-04, UM-06, UM-09, UM-10 against `https://192.168.99.69:18093` stay **BLOCKED** until a real directory, Casdoor login, and the delivered build are connected. Turn the gate on only after `ASEXT_BOOTSTRAP_ADMIN_SUBJECT` has created the first admin.

```text
python -m pytest tests/unit/test_platform_members.py -q
python -m ruff check packages/python/src tests
python scripts/check_openapi.py
```
