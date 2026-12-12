# Known issues — Phase 03

| ID | Area | Description | Mitigation |
| --- | --- | --- | --- |
| K03-01 | WeKnora | No live provider; `KnowledgeProvider` optional | Fake in tests; BLOCKED formal AT-03-07 |
| K03-02 | Delegation | `NoopDelegationProvider` fails employee-bound MCP | Mark `employee_delegation` items UNAVAILABLE |
| K03-03 | Assets | Skill push reads local `asset_blob.path` | Register blobs via admin/DB; no blob UI P0 |
| K03-04 | MCP token | Assembly token in DB; rotate on re-assembly | Release + new session for token rotation |
| K03-05 | Industry 4× Skill | Attachment list unconfirmed | See `examples/industry-analyst.blocked.md` |