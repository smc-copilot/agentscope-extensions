PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS employee_identity (
    employee_id TEXT PRIMARY KEY,
    display_name TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    identity_source TEXT,
    dept_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS department (
    dept_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    parent_dept_id TEXT REFERENCES department(dept_id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_binding (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employee_identity(employee_id) ON DELETE CASCADE,
    role_id TEXT NOT NULL,
    source TEXT,
    valid_until TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_role_binding_employee_role
    ON role_binding(employee_id, role_id);

CREATE TABLE IF NOT EXISTS expert_grant (
    grant_id TEXT PRIMARY KEY,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    permission TEXT NOT NULL,
    status TEXT NOT NULL,
    valid_from TEXT,
    valid_until TEXT,
    created_by TEXT,
    reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_expert_grant_expert
    ON expert_grant(expert_id);
CREATE INDEX IF NOT EXISTS idx_expert_grant_subject
    ON expert_grant(subject_type, subject_id);

CREATE TABLE IF NOT EXISTS subscription_request (
    request_id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL,
    dept_id TEXT,
    expert_id TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    requested_permissions TEXT,
    approved_permissions TEXT,
    expires_at TEXT,
    valid_until TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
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
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_subject_version (
    subject_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_expert_version (
    expert_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS session_binding (
    session_id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL,
    dept_id TEXT,
    expert_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    workspace_id TEXT,
    auth_version INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_binding (
    workspace_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES session_binding(session_id) ON DELETE CASCADE,
    employee_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    runtime_ref TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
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
    timestamp TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS outbox_event (
    event_id TEXT PRIMARY KEY,
    aggregate_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    published_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_outbox_unpublished
    ON outbox_event(published_at)
    WHERE published_at IS NULL;

CREATE TABLE IF NOT EXISTS revoke_barrier (
    id TEXT PRIMARY KEY,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    expert_id TEXT NOT NULL,
    permission TEXT NOT NULL,
    revoked_at TEXT NOT NULL,
    reason TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_revoke_barrier
    ON revoke_barrier(subject_type, subject_id, expert_id, permission);

CREATE TABLE IF NOT EXISTS employee_native_mapping (
    employee_id TEXT PRIMARY KEY,
    native_user_id TEXT NOT NULL,
    source TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);