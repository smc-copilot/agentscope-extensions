CREATE TABLE IF NOT EXISTS workbench_intent (
    subject TEXT NOT NULL,
    op TEXT NOT NULL,
    intent_hash TEXT NOT NULL,
    meta TEXT NOT NULL,
    phase TEXT NOT NULL CHECK (phase IN ('PREPARED','DISPATCHED','IDENTIFIED','BOUND','REJECTED')),
    agent_id TEXT,
    expert_id TEXT,
    closed INTEGER NOT NULL DEFAULT 0 CHECK (closed IN (0,1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(subject,op)
);
CREATE TABLE IF NOT EXISTS workbench_event (
    event_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    created_at TEXT NOT NULL
);
INSERT INTO schema_version(version) VALUES (12) ON CONFLICT DO NOTHING;
