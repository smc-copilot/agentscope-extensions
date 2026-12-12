# Route access decision (P00-09)

> **V1.1 correction:** authoritative policy is
> `deliverables/phase-00/route-access-decision.md`. Extension does **not**
> re-verify Casdoor JWT; it consumes a trusted principal then calls native APIs.

- Date: 2026-12-12
- AgentScope commit: `64e1ac65338a71e6f115461d03938d3eca522dbf`
- Inventory: `unauthenticated-route-inventory.csv` (127 routes)

## 1. Fact summary (not a vulnerability label)

| Metric | Count |
| --- | --- |
| Native routes | 127 |
| Routes with FastAPI Security / Bearer / API-key / OAuth2 | **0** |
| Routes with `Depends(get_current_user_id)` (`X-User-ID`) | 111 |
| Routes with inline `X-User-ID` or signed download token | 3 |
| Routes with neither identity nor auth dependency | 13 |

Upstream design assumption (quoted in source): `X-User-ID` is a **temporary
identity mechanism, not authentication**; deployment is assumed trusted; JWT is
expected later (`deps.py`, workspace router comments).

Default `resource_access_policy` is `DenyAllResourceAccessPolicy` — cross-owner
share denied; this is **not** HTTP authentication.

## 2. Decision legend

| Code | Meaning |
| --- | --- |
| `ALLOW_INTERNAL` | Reachable only on the internal network / health probes |
| `GATEWAY_BLOCK` | Reverse proxy / gateway must not expose to untrusted clients |
| `EXT_PROXY` | Only Extension (after Casdoor JWT verification) may call; Extension sets trusted identity |

## 3. Policy for Phase 1

1. **Do not** expose AgentScope HTTP directly to employees or the public
   internet.
2. Expert Console and Expert CRUD talk to **Extension**. Extension, after
   verifying Casdoor JWT (`iss`/`aud`/`exp`/`nbf`/`sub`), may call native Agent
   APIs on a private network and inject a **server-side** user id.
3. Client-supplied `X-User-ID` must **never** override a verified principal
   (stage baseline V1.2 §7.1).
4. Catalog / schema routes without identity (13 rows) are still
   `GATEWAY_BLOCK` unless intentionally published behind the same auth gate.
5. `/health` may be `ALLOW_INTERNAL` for orchestrator probes; prefer a
   dedicated probe path that does not require forging `X-User-ID`.

## 4. Mapping to earlier `dependency_absent: 16`

The prior scan figure of 16 is **not** reused as a vulnerability count. This
audit recounts from source: **0** routes have HTTP auth dependencies; **13**
have no identity dependency at all; the remainder rely on unverified
`X-User-ID`. Qualitative decisions are in the CSV `decision` column.
