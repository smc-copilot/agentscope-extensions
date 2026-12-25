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

-- Phase 3 resource assembly (schema v7). See storage/migrations/007_resources.sql.

CREATE TABLE IF NOT EXISTS resource_plan (
    plan_id TEXT PRIMARY KEY,
    expert_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    status TEXT NOT NULL,
    plan_digest TEXT,
    owner_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    updated_by TEXT NOT NULL,
    runtime_profile_id TEXT,
    UNIQUE (expert_id, revision)
);

CREATE TABLE IF NOT EXISTS resource_item (
    item_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES resource_plan(plan_id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    resource_ref TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '',
    digest TEXT NOT NULL DEFAULT '',
    required BOOLEAN NOT NULL DEFAULT TRUE,
    depends_on JSONB NOT NULL DEFAULT '[]',
    config_json JSONB NOT NULL DEFAULT '{}',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS runtime_profile (
    profile_id TEXT PRIMARY KEY,
    expert_id TEXT NOT NULL,
    image_digest TEXT NOT NULL DEFAULT '',
    dependency_lock_ref TEXT NOT NULL DEFAULT '',
    mount_policy_ref TEXT NOT NULL DEFAULT '',
    egress_policy_ref TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_blob (
    blob_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    digest TEXT NOT NULL,
    version TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS session_assembly (
    assembly_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE,
    workspace_id TEXT NOT NULL DEFAULT '',
    expert_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    client_id TEXT NOT NULL DEFAULT '',
    plan_id TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    plan_digest TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1,
    trace_id TEXT NOT NULL DEFAULT '',
    assembly_token TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS assembly_item_result (
    assembly_id TEXT NOT NULL REFERENCES session_assembly(assembly_id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    resolved_ref TEXT NOT NULL DEFAULT '',
    observed_digest TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL,
    reason_code TEXT NOT NULL DEFAULT '',
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    PRIMARY KEY (assembly_id, item_id)
);

CREATE TABLE IF NOT EXISTS resource_event (
    event_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL DEFAULT '',
    task_id TEXT NOT NULL DEFAULT '',
    trace_id TEXT NOT NULL DEFAULT '',
    actor_type TEXT NOT NULL,
    subject_ref TEXT NOT NULL,
    action TEXT NOT NULL,
    decision TEXT NOT NULL DEFAULT '',
    auth_version TEXT NOT NULL DEFAULT '',
    payload_json JSONB NOT NULL DEFAULT '{}',
    timestamp TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS resource_grant (
    grant_id TEXT PRIMARY KEY,
    assembly_id TEXT NOT NULL REFERENCES session_assembly(assembly_id) ON DELETE CASCADE,
    resource_ref TEXT NOT NULL,
    permission TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (assembly_id, resource_ref, permission)
);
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
