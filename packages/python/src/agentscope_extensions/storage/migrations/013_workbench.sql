CREATE TABLE IF NOT EXISTS expert_draft (
    expert_id TEXT PRIMARY KEY REFERENCES experts(expert_id),
    edit_version BIGINT NOT NULL CHECK(edit_version BETWEEN 1 AND 9007199254740991),
    source_token TEXT NOT NULL,
    source_snapshot TEXT NOT NULL,
    body TEXT NOT NULL,
    content_digest TEXT NOT NULL,
    editor TEXT NOT NULL,
    saved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS draft_receipt (
    subject TEXT NOT NULL,
    expert_id TEXT NOT NULL REFERENCES experts(expert_id),
    action TEXT NOT NULL,
    request_key TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    receipt TEXT NOT NULL,
    PRIMARY KEY(subject,expert_id,action,request_key)
);
INSERT INTO schema_version(version) VALUES (13) ON CONFLICT DO NOTHING;
