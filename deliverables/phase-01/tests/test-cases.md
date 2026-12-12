# Test cases

## Unit (`tests/unit`, 29 tests)

- Auth / spoof / role gate
- Expert CRUD, archive + include_archived, health tri-state, orphan cleanup/record
- Taxonomy 409, folder uniqueness, invalid refs 400
- Adapter Basic/Origin/Accept, record-id-only, AUTH_FAILED / TIMEOUT mapping
- OpenAPI ↔ FastAPI path contract
- Production rejects mock auth

## Integration (`tests/integration`, marker `integration`)

| Scenario | Result |
| --- | --- |
| A create + health + debug SPA | PASS |
| B bind record id / reject data.id & missing | PASS |
| C edit + archive; Agent retained | PASS |
| E closed port 502/504; wrong Basic AUTH_FAILED | PASS |
| D mock employee 403 / spoof 400 | PASS |

JUnit: `junit-unit.xml`, `junit-results.xml` (integration). See `integration-report.md`.
