-- Enterprise PostgreSQL schema: Phase 1 experts + Phase 2 authorization.
-- Apply via your migration tool; not wired to runtime in v0.5.0.

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS folders (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_folders_category_name
    ON folders(category_id, name);

CREATE TABLE IF NOT EXISTS tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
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
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    deleted_at TIMESTAMPTZ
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
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_experts_name ON experts(name);
CREATE INDEX IF NOT EXISTS idx_experts_owner ON experts(owner_id);
CREATE INDEX IF NOT EXISTS idx_experts_status ON experts(status);
CREATE INDEX IF NOT EXISTS idx_experts_deleted ON experts(deleted_at);

CREATE TABLE IF NOT EXISTS employee_identity (
    employee_id TEXT PRIMARY KEY,
    display_name TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    identity_source TEXT,
    dept_id TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS department (
    dept_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    parent_dept_id TEXT REFERENCES department(dept_id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS role_binding (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employee_identity(employee_id) ON DELETE CASCADE,
    role_id TEXT NOT NULL,
    source TEXT,
    valid_until TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    UNIQUE (employee_id, role_id)
);

CREATE TABLE IF NOT EXISTS expert_grant (
    grant_id TEXT PRIMARY KEY,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    permission TEXT NOT NULL,
    status TEXT NOT NULL,
    valid_from TIMESTAMPTZ,
    valid_until TIMESTAMPTZ,
    created_by TEXT,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_expert_grant_expert ON expert_grant(expert_id);
CREATE INDEX IF NOT EXISTS idx_expert_grant_subject
    ON expert_grant(subject_type, subject_id);

CREATE TABLE IF NOT EXISTS subscription_request (
    request_id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL,
    dept_id TEXT,
    expert_id TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_subscription_pending
    ON subscription_request(employee_id, expert_id)
    WHERE status = 'PENDING';

CREATE TABLE IF NOT EXISTS approval_record (
    approval_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES subscription_request(request_id) ON DELETE CASCADE,
    approver_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_subject_version (
    subject_id TEXT PRIMARY KEY,
    version BIGINT NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_expert_version (
    expert_id TEXT PRIMARY KEY,
    version BIGINT NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS session_binding (
    session_id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL,
    dept_id TEXT,
    expert_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    workspace_id TEXT,
    auth_version BIGINT NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_binding (
    workspace_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES session_binding(session_id) ON DELETE CASCADE,
    employee_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    runtime_ref TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS authorization_audit (
    event_id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    actor_context TEXT NOT NULL DEFAULT 'unknown',
    subject TEXT,
    expert_id TEXT,
    action TEXT NOT NULL,
    decision TEXT,
    reason TEXT,
    timestamp TIMESTAMPTZ NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS outbox_event (
    event_id TEXT PRIMARY KEY,
    aggregate_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    published_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_outbox_unpublished
    ON outbox_event(created_at)
    WHERE published_at IS NULL;

CREATE TABLE IF NOT EXISTS revoke_barrier (
    id TEXT PRIMARY KEY,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    permission TEXT NOT NULL,
    revoked_at TIMESTAMPTZ NOT NULL,
    reason TEXT,
    UNIQUE (subject_type, subject_id, expert_id, permission)
);