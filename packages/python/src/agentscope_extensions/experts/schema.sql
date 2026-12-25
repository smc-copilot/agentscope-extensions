PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS folders (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experts (
    expert_id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    owner_id TEXT NOT NULL,
    status TEXT NOT NULL,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    folder_id TEXT REFERENCES folders(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    native_owner_id TEXT
);

CREATE TABLE IF NOT EXISTS expert_tags (
    expert_id TEXT NOT NULL REFERENCES experts(expert_id) ON DELETE CASCADE,
    tag_id TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (expert_id, tag_id)
);

CREATE TABLE IF NOT EXISTS orphan_agents (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    error TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Quarantine for pre-v8 databases that already hold several active bindings
-- for one agent_id. Populated by the migration; writes for those agents are
-- blocked until an operator resolves them.
CREATE TABLE IF NOT EXISTS expert_binding_conflicts (
    agent_id TEXT PRIMARY KEY,
    expert_ids_json TEXT NOT NULL,
    detected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS expert_audit (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    expert_id TEXT,
    agent_id TEXT,
    result TEXT NOT NULL,
    detail_json TEXT,
    created_at TEXT NOT NULL
);

-- uq_experts_active_agent is created by db.migrate(), not here: an upgraded
-- database may still contain duplicates and must not fail at connect time.
CREATE INDEX IF NOT EXISTS idx_experts_name ON experts(name);
CREATE INDEX IF NOT EXISTS idx_experts_owner ON experts(owner_id);
CREATE INDEX IF NOT EXISTS idx_experts_status ON experts(status);
CREATE INDEX IF NOT EXISTS idx_experts_deleted ON experts(deleted_at);
CREATE INDEX IF NOT EXISTS idx_orphan_agents_agent ON orphan_agents(agent_id);
CREATE INDEX IF NOT EXISTS idx_expert_audit_agent ON expert_audit(agent_id);
CREATE INDEX IF NOT EXISTS idx_expert_audit_expert ON expert_audit(expert_id);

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
