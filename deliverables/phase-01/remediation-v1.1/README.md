# Phase 01 remediation — PRD-01 V1.1 (native-hosted Expert governance)

Branch: `fix/phase1-native-expert-governance`
Package: `agentscope-extensions` **0.7.0**
Native baseline: `smc-copilot/agentscope` @ `2a736ad65c8be91f59717bb6093af0d8f7633a98` (tag v2.0.13)

The V1.0 pack shipped a standalone console with its own login and its own
agent list. V1.1 removes that second front door: the governance screens are
compiled **into** the locked native web host, the browser never holds a token
or chooses a user id, and the native agent list is read server-side as the
administrator the trusted entry forwarded.

Two statuses are used throughout, and they are not interchangeable:

- **本地已验证** — a command was run on a developer machine on this branch and
  its output is in `evidence/`.
- **待验证** — the mechanism exists but the proof needs CI, a deployed
  environment, or an account that does not exist yet. Nothing here is counted
  as passing on the strength of code review.

## How to run

```powershell
# everything that can be checked locally (fast: no pnpm install, no browser)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-phase1.ps1 `
    -NativeRepo ..\agentscope -SkipPythonBuild

# add the composed build and the browser suite
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-phase1.ps1 `
    -NativeRepo ..\agentscope -Build -E2E
```

Runs on Windows PowerShell 5.1 and on `pwsh` 7+. `-NativeRepo` can be omitted
when `$env:ASEXT_NATIVE_REPO` is set or `../agentscope` is a sibling of the
repository; any candidate without the locked commit is rejected rather than
used.

`verify-phase1.ps1` writes `evidence/summary.json` (per-step command, exit
code, duration, tool versions, resolved native commit) plus one log per step
under `evidence/logs/`, and exits non-zero if any step failed.

### Local run of record

`evidence/summary.json` from the run that backs this pack — Windows,
PowerShell 5.1.19041.1, Python 3.12.10, ruff 0.15.12, Node v24.14.1, native
checkout at the locked commit:

| Step | Result | Duration |
| --- | --- | --- |
| Ruff lint | PASS | 0.0s |
| Ruff format check | PASS | 0.0s |
| Unit tests (`tests/unit`) | PASS | 23.3s |
| OpenAPI contract | PASS | 1.4s |
| Python sdist + wheel | PASS | 6.0s |
| Console governance unit tests (31) | PASS | 1.5s |
| Compose locked native host (prepare) | PASS | 13.9s |
| Composition guard (prepare.test) | PASS | 1.0s |
| Composed governance build | PASS | 43.1s |
| E2E spec typecheck | PASS | 0.9s |
| Governance E2E (9 specs) | PASS | 9.4s |

Verdict **PASS** (11 passed / 0 failed / 0 skipped). The rebuild reproduced
`artifact_sha256 = 935e9fde5e676414df99263ca0c256a51b61b4f982d8b3136f073f44226e6243`
byte-for-byte against the previous dist, so the composition is deterministic
for this lock.

Individual gates:

```bash
ruff check packages/python/src tests && ruff format --check packages/python/src tests
python -m pytest tests/unit
python scripts/check_openapi.py

cd packages/console
npm run governance:test             # vitest, host-free governance modules
npm run governance:prepare          # compose the locked native host into .work/host
npm run governance:prepare:test     # negative control: drifted anchor must fail
npm run governance:build            # native build + composed build -> dist-governance/
npm run governance:e2e              # Playwright against dist-governance/
```

First E2E run only:

```bash
cd tests/e2e && npm install && npx playwright install chromium
npm run typecheck                   # specs compile against @playwright/test
```

The E2E stack can also be left up for manual checks:

```bash
python tests/e2e/harness/run_harness.py --keep-running
# then open http://127.0.0.1:18090/__harness/login?as=admin
```

## What is reused, and what is new

Nothing in the native repository is modified. `governance:prepare` exports the
locked commit with `git archive` into `packages/console/.work/host`, applies
exact-match patches there, and fails if any anchor moved — so "reused" means
compiled from the locked source, not copied and edited.

| Area | Source | Status in V1.1 |
| --- | --- | --- |
| App shell, router, `AppLayout`, `AppSidebar`, UI primitives, theme | native `examples/web_ui/frontend` @ lock | reused as-is; two insertion patches (route children, one nav item) |
| `QueryClientProvider`, `Toaster`, `i18next` instance | native | reused; governance adds only the `governance.*` locale subtree |
| `useAgents`, `AgentSelect`, `EditAgentDialog`, agent schema v2 form | native | reused for native-side reads and native edits |
| Native API client `@/api/client` | native | reused, patched twice: same-origin `/native-api` base, and no browser-sent `X-User-ID` |
| Setup page / `server_url` prompt | native | removed in the management build; the browser cannot retarget the API |
| Governance pages, hooks, api client, capability lib | **new**, `packages/console/src/governance/` | the only business code in the console |
| Expert API, auth deps, `GovernanceService`, `/expert-governance/overview` | existing Extension code on this branch | reused unchanged by the harness |
| Standalone V1.0 console (login page, bearer token, own agent list) | — | moved to `packages/console/legacy/`, not built and not served; `governance:build` fails if `LoginPage`, `VITE_MOCK_TOKEN` or `asext.console.token` appear in the composed dist |
| E2E harness (native stub, trusted entry, runner) and Playwright specs | **new**, `tests/e2e/` | — |
| CI `lint-test-build` matrix (py 3.11 / 3.12) | existing | kept unchanged |
| CI `contracts` and `governance` jobs | **new** | `governance` checks out the native repo at the locked commit |

## Build pointers

| Thing | Path | Notes |
| --- | --- | --- |
| Composition lock | `packages/console/native-host/lock.json` | `native_sha`, per-file sha256, patch anchors with expected hit counts |
| Composed host (intermediate) | `packages/console/.work/host/` | regenerated on every prepare; never committed |
| Patch report | `packages/console/.work/patch-report.json` | anchors found, patches applied, native repo + sha |
| Composed dist | `packages/console/dist-governance/` | published atomically, with rollback to the previous dist on failure |
| Dist manifest | `packages/console/dist-governance/manifest.json` | `native_sha`, `lockfile_sha256`, `patch_report_sha256`, `artifact_sha256`, `built_at` |
| Dist location override | `ASEXT_GOVERNANCE_DIST` | read by the harness entry and by `governance:e2e` |
| Native checkout discovery | `-NativeRepo`, `ASEXT_NATIVE_REPO`, `--native-repo`, sibling `../agentscope` | every path is rejected unless `git rev-parse` finds the locked commit |

The harness starts the Extension with the same configuration the production
entry implies, so a spec cannot pass under settings nobody would deploy:

| Variable | Harness value | Why |
| --- | --- | --- |
| `ASEXT_AUTH_MODE` | `forwarded` | mock bearer tokens are never exercised by the browser suite |
| `ASEXT_NATIVE_IDENTITY_MODE` | `forwarded_header` | the native user id comes from `X-AS-Native-User-Id` behind a verified proof |
| `ASEXT_IDENTITY_FORWARD_SECRET` | generated per run | the entry is the only holder; a forged header gets 401 |
| `ASEXT_AGENTSCOPE_BASE_URL` | the stub | every native call is counted |
| `ASEXT_SQLITE_PATH` | fresh temp file per run | a binding from a previous run cannot make a later run pass |

## Requirement status (S1-01 … S1-17)

Evidence paths are relative to the repository root. `summary.json` and
`logs/` below mean `deliverables/phase-01/remediation-v1.1/evidence/`.

| ID | Requirement | Local status | Evidence | 待验证 |
| --- | --- | --- | --- | --- |
| S1-01 | Expert API + console for managers | 本地已验证 — governance pages render inside the composed native host; `/experts` reachable for an admin session | `tests/e2e/specs/scenario-b-bind-unmanaged.spec.ts`, `summary.json` | Deployed entry point in front of the real AgentScope |
| S1-02 | Role gate `platform_admin` / `expert_developer` | 本地已验证 — `require_governance_manager` refuses an employee on list, overview and bind; forged `X-AS-*` headers are stripped by the entry | `tests/e2e/specs/employee-denied.spec.ts`, `tests/unit/test_auth.py` | Real role claims from Casdoor (see T1-03) |
| S1-03 | Create expert + native agent | 本地已验证 for the API path (`mode=create_agent` unit-tested) | `tests/unit/test_experts.py` | Create-and-bind through the browser dialog, which needs the browser-side native write path (see Known gaps #1) |
| S1-04 | Bind a visible agent by record id | 本地已验证 — bind by record id succeeds, bind by nested `data.id` is refused, read-only shares are refused, and the native service sees **zero** writes | `tests/e2e/specs/scenario-b-bind-unmanaged.spec.ts`, `tests/unit/test_governance_bind.py` | Per-user visibility through the production entry (V1.0 limitation: public nginx mapped everyone to Basic `admin`) |
| S1-05 | List / search / filters | 本地已验证 — overview filters, tabs and paging are URL-driven and unit-tested | `packages/console/src/governance/__tests__/`, `tests/unit/test_governance_overview.py` | Behaviour at production list sizes |
| S1-06 | Detail health + `debug_url` | 本地已验证 — detail page shows the bound record id and the tri-state health badge; `debug_url` is built from `ASEXT_NATIVE_UI_BASE_URL` | `tests/e2e/specs/scenario-b-bind-unmanaged.spec.ts` | Clicking through to a real native chat session |
| S1-07 | Edit metadata / taxonomy | 本地已验证 at the API and form-validation level | `tests/unit/test_experts.py`, `packages/console/src/governance/__tests__/bindForm.test.ts` | Browser round-trip of a metadata save |
| S1-08 | Soft archive; native agent retained | 本地已验证 — archive is governance-side only; the stub records no native delete | `tests/unit/test_experts.py`, native stub `/__metrics` | Archive through the browser dialog |
| S1-09 | Taxonomy CRUD + 409 when referenced | 本地已验证 | `tests/unit/test_experts.py` | — |
| S1-10 | Native UI jump | 本地已验证 — same router and same origin, so the jump is an in-app navigation rather than a cross-origin link | `packages/console/src/governance/pages/ExpertGovernancePage.tsx` | A real native chat page at the far end |
| S1-11 | Upstream fault → `UNKNOWN` / 502 | 本地已验证 — forbidden / unavailable / invalid / partial are four distinct source states and never collapse into an empty list | `tests/unit/test_agentscope_adapter.py`, `tests/unit/test_governance_overview.py` | Fault injection against the real native service |
| S1-12–14 | Identity consumption; spoof rejected | 本地已验证 — browser-sent `X-User-ID` and `X-AS-*` are dropped at the entry, an unsigned session is 401, and the native stub never saw a call without an identity | `tests/e2e/specs/scenario-b-bind-unmanaged.spec.ts`, `tests/unit/test_auth.py`, `tests/unit/test_actor_context.py` | Live forwarder (T1-03) |
| S1-15 | Employee native UI gate | 本地已验证 **in the harness** — an employee session is refused the governance screen, the detail URL and every governance API call | `tests/e2e/specs/employee-denied.spec.ts` | 待验证 on the deploy: V1.0 had only one `admin` account, so an employee login still cannot be exercised there (T1-04) |
| S1-16 | OpenAPI contract | 本地已验证 — bidirectional route check plus per-operation schema and status-code checks | `scripts/check_openapi.py`, `logs/openapi-contract.log` | — |
| S1-17 | CI for console + OpenAPI | Workflow written: `contracts` and `governance` jobs added, py 3.11/3.12 matrix kept | `.github/workflows/ci.yml` | 待验证 — never executed. Pushing the workflow needs the `workflow` OAuth scope, and the `governance` job needs `secrets.NATIVE_REPO_TOKEN` to check out `smc-copilot/agentscope` at the locked commit. The job fails loudly rather than skipping when that secret is absent. |
| T1-03 | Live Casdoor forwarder | Not attempted | — | 待验证 / BLOCKED — no Casdoor in front of the deploy |
| T1-04 | Employee account on the deploy | Not attempted | — | 待验证 / BLOCKED — account not provisioned |

## E2E harness shape

```text
tests/e2e/harness/native_stub.py   :18092  native agent slice + /__metrics call counters
tests/e2e/harness/entry.py         :18090  composed dist + /api and /native-api proxies + login
tests/e2e/harness/run_harness.py           ordered startup, health gates, Playwright, teardown
tests/e2e/run-e2e.mjs                      preflight (dist, Playwright) then run_harness.py
tests/e2e/specs/                           scenario-b-bind-unmanaged, employee-denied
```

Design choices worth knowing before reading a failure:

- **Record ids are random per run.** The stub reseeds with fresh ids, so a spec
  has to read `/__agents` and pick deliberately. Nothing can pass by
  hardcoding an id.
- **One seeded record is a trap.** Every record carries a nested `data.id` that
  differs from its record id, and one extra record is seeded whose record id
  *is* another record's `data.id`, with the same display name, owned by a
  different native user and shared read-only. Matching the nested id lands on
  a record that cannot be bound, which is why the "bind by nested id" case
  expects a refusal and the detail assertion matches the record id exactly.
- **Native writes are counted, not assumed.** `/__metrics` reports per-route
  counters, a write log, and which native identity each call carried. The
  binding specs assert `writes.total == 0` and
  `identities.missing_user_id == 0`.
- **Identity is minted only at the entry.** `/__harness/login?as=…` accepts
  `admin`, `developer` and `employee` and nothing else; the session cookie is
  HMAC-signed, so a tampered cookie is no session rather than a different one.

## Known gaps

1. **Browser-side native API calls fail in the composed build.**
   `governance:prepare` patches `getBaseUrl()` to return the relative
   `'/native-api'`, but the native client does
   `new URL(path, baseUrl ?? getBaseUrl())`, and `new URL` rejects a relative
   base with `TypeError: Invalid URL`. Every native call made *from the
   browser* therefore rejects before it is sent.
   Observable effects: the bind dialog's native agent picker falls back to the
   summary picker and reports that the native list could not be read; "Edit
   native definition" on the detail page stays disabled; create-and-bind
   cannot complete from the UI.
   Not affected: everything the Extension does server-side, which is the whole
   governance path — the overview, the visibility re-check and the bind itself
   read the native list from the API process, which is why scenario B passes.
   The entry's `/native-api` proxy is verified directly at the HTTP level
   instead (`the entry decides the native identity, not the browser`).
   Fix is one line in `prepare.mjs`'s `patchClient` — return an absolute
   same-origin base such as `` `${window.location.origin}/native-api` `` —
   and is **not applied here** because it changes the composed artifact hash.
2. **`governance:build` needs pnpm and a full native install.** It runs
   `pnpm install --frozen-lockfile` in the exported host, so the first build on
   a machine is slow and needs network access.
3. **Create is still not idempotent.** A retry after a failed create may leave
   a second native agent; check the list and `orphan_agents` before retrying.
   Unchanged from V1.0 and deliberately deferred.
4. **`tests/e2e` has its own `package.json`** and no lockfile is committed, so
   CI installs with `npm install` rather than `npm ci`.
