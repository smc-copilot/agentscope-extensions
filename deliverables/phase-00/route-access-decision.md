# Route access decision (FR-00-07)

- Date: 2026-12-12
- AgentScope commit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Inventory: `route-access-matrix.csv` (Phase 1 focus + summary of prior 127-route scan)

## Fact summary

| Metric | Count |
| --- | --- |
| Native routes (prior full scan) | 127 |
| Routes with FastAPI Bearer/OAuth2 Security | **0** |
| Routes using `X-User-ID` dependency | majority of management APIs |
| Phase 1 Agent CRUD + schema + debug UI | see matrix CSV |

`dependency_absent: 16` from older scans is a **clue only**, not a CVE count.

## Decision legend

| Code | Meaning |
| --- | --- |
| `ALLOW_INTERNAL` | Internal probes only |
| `GATEWAY_BLOCK` | Must not be exposed to untrusted clients |
| `EXT_PROXY` | Callable from Extension **after** Extension has a trusted principal; Extension sets server-side `X-User-ID` to that subject |
| `NATIVE_UI_GATE` | Native Web UI behind same deploy auth/gateway; not Extension Casdoor |

## Phase 1 policy (corrected)

1. Do not expose AgentScope HTTP to employees/public directly.
2. Expert Console talks to **Extension**. Extension authorizes Expert ops using
   the **forwarded or mock** principal — it does **not** re-verify Casdoor JWT.
3. When calling native Agent APIs, Extension injects **server-side** `X-User-ID`
   equal to the trusted subject.
4. Client `X-User-ID` must never override verified identity on Extension.
5. Native debug UI (`/chat/...`) is `NATIVE_UI_GATE` / `GATEWAY_BLOCK` for
   ordinary employees.

## Mapping to Extension

| Native surface | Decision |
| --- | --- |
| `GET/POST /agent/`, schema | `EXT_PROXY` |
| `DELETE /agent/{id}` (cleanup) | `EXT_PROXY` |
| `/chat/:agentId?...` | `NATIVE_UI_GATE` |
| `/health` | `ALLOW_INTERNAL` |
