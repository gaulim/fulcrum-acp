"""SQLite DDL schema — single source of truth for all SQLite adapters."""

SCHEMA = """\
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY,
    target_agent TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    result TEXT,
    error TEXT,
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS agent_status (
    name TEXT PRIMARY KEY,
    squad TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'IDLE',
    last_heartbeat TEXT,
    current_command_id TEXT,
    iteration_count INTEGER DEFAULT 0,
    total_commands_processed INTEGER DEFAULT 0,
    total_failures INTEGER DEFAULT 0,
    session_id TEXT
);

CREATE TABLE IF NOT EXISTS kv_store (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    ttl INTEGER DEFAULT 0,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS agent_configs (
    name TEXT PRIMARY KEY,
    squad TEXT NOT NULL DEFAULT 'default',
    model TEXT NOT NULL DEFAULT 'sonnet',
    worktree TEXT NOT NULL DEFAULT '.',
    ralph_loop_enabled INTEGER NOT NULL DEFAULT 0,
    ralph_loop_storage TEXT NOT NULL DEFAULT 'external',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_commands_status ON commands(status);
CREATE INDEX IF NOT EXISTS idx_commands_target ON commands(target_agent);
"""
