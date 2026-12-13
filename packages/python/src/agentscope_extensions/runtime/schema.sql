PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS invocation (
  invocation_id TEXT PRIMARY KEY,
  request_id TEXT NOT NULL UNIQUE,
  session_id TEXT,
  native_session_id TEXT,
  expert_id TEXT NOT NULL,
  agent_id TEXT NOT NULL,
  employee_id TEXT NOT NULL,
  native_user_id TEXT NOT NULL,
  message_id TEXT,
  status TEXT NOT NULL,
  result_summary TEXT,
  auth_version INTEGER NOT NULL DEFAULT 0,
  error_code TEXT,
  input_digest TEXT,
  app_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_invocation_session ON invocation(session_id);
CREATE INDEX IF NOT EXISTS idx_invocation_employee ON invocation(employee_id);