-- Phase 3 resource assembly (schema v7).

CREATE TABLE IF NOT EXISTS resource_plan (
    plan_id TEXT PRIMARY KEY,
    expert_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    status TEXT NOT NULL,
    plan_digest TEXT,
    owner_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    runtime_profile_id TEXT,
    UNIQUE (expert_id, revision)
);

CREATE INDEX IF NOT EXISTS idx_resource_plan_expert_status
    ON resource_plan(expert_id, status);

CREATE TABLE IF NOT EXISTS resource_item (
    item_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES resource_plan(plan_id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    resource_ref TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '',
    digest TEXT NOT NULL DEFAULT '',
    required INTEGER NOT NULL DEFAULT 1,
    depends_on TEXT NOT NULL DEFAULT '[]',
    config_json TEXT NOT NULL DEFAULT '{}',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_resource_item_plan ON resource_item(plan_id);

CREATE TABLE IF NOT EXISTS runtime_profile (
    profile_id TEXT PRIMARY KEY,
    expert_id TEXT NOT NULL,
    image_digest TEXT NOT NULL DEFAULT '',
    dependency_lock_ref TEXT NOT NULL DEFAULT '',
    mount_policy_ref TEXT NOT NULL DEFAULT '',
    egress_policy_ref TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_blob (
    blob_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    digest TEXT NOT NULL,
    version TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_blob_digest ON asset_blob(digest);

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
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_session_assembly_expert
    ON session_assembly(expert_id, created_at DESC);

CREATE TABLE IF NOT EXISTS assembly_item_result (
    assembly_id TEXT NOT NULL REFERENCES session_assembly(assembly_id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    resolved_ref TEXT NOT NULL DEFAULT '',
    observed_digest TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL,
    reason_code TEXT NOT NULL DEFAULT '',
    started_at TEXT,
    finished_at TEXT,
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
    payload_json TEXT NOT NULL DEFAULT '{}',
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resource_grant (
    grant_id TEXT PRIMARY KEY,
    assembly_id TEXT NOT NULL REFERENCES session_assembly(assembly_id) ON DELETE CASCADE,
    resource_ref TEXT NOT NULL,
    permission TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (assembly_id, resource_ref, permission)
);

CREATE INDEX IF NOT EXISTS idx_resource_grant_assembly
    ON resource_grant(assembly_id);