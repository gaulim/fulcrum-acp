"""SQLite-based PersistencePort implementation for orchestration state."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite

from fulcrum.adapters.schema import SCHEMA
from fulcrum.domain.agent import AgentConfig, AgentStatus
from fulcrum.domain.command import Command, CommandStatus
from fulcrum.ports.persistence_port import PersistencePort

logger = logging.getLogger(__name__)


class SQLitePersistence(PersistencePort):
    """PersistencePort backed by SQLite for orchestration state."""

    def __init__(self, config: dict) -> None:
        self._db_path: str = config["path"]
        self._db: aiosqlite.Connection | None = None

    async def _ensure_db(self) -> aiosqlite.Connection:
        """Lazily open the database connection and create the schema."""
        if self._db is None:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
            self._db = await aiosqlite.connect(self._db_path)
            await self._db.execute("PRAGMA journal_mode=WAL")
            await self._db.executescript(SCHEMA)
            await self._db.commit()
        return self._db

    async def save_command(self, command: Command) -> None:
        """Upsert a command into the commands table."""
        db = await self._ensure_db()
        now = datetime.now(UTC).isoformat()
        await db.execute(
            """INSERT INTO commands
               (id, target_agent, payload, status, created_at, trace_id,
                result, error, retry_count, max_retries, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   status = excluded.status,
                   result = excluded.result,
                   error = excluded.error,
                   retry_count = excluded.retry_count,
                   updated_at = excluded.updated_at""",
            (
                command.id,
                command.target_agent,
                command.payload,
                command.status.value,
                command.created_at,
                command.trace_id,
                command.result,
                command.error,
                command.retry_count,
                command.max_retries,
                now,
            ),
        )
        await db.commit()

    async def find_command(self, command_id: str) -> Command | None:
        """Retrieve a command by ID."""
        db = await self._ensure_db()
        async with db.execute(
            """SELECT id, target_agent, payload, status, created_at, trace_id,
                      result, error, retry_count, max_retries
               FROM commands WHERE id = ?""",
            (command_id,),
        ) as cursor:
            row = await cursor.fetchone()
        if not row:
            return None
        return Command(
            id=row[0],
            target_agent=row[1],
            payload=row[2],
            status=CommandStatus(row[3]),
            created_at=row[4],
            trace_id=row[5],
            result=row[6],
            error=row[7],
            retry_count=row[8],
            max_retries=row[9],
        )

    async def save_agent_status(self, status: AgentStatus) -> None:
        """Upsert agent runtime status."""
        db = await self._ensure_db()
        await db.execute(
            """INSERT INTO agent_status
               (name, squad, status, last_heartbeat, current_command_id,
                iteration_count, total_commands_processed, total_failures, session_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                   squad = excluded.squad,
                   status = excluded.status,
                   last_heartbeat = excluded.last_heartbeat,
                   current_command_id = excluded.current_command_id,
                   iteration_count = excluded.iteration_count,
                   total_commands_processed = excluded.total_commands_processed,
                   total_failures = excluded.total_failures,
                   session_id = excluded.session_id""",
            (
                status.name,
                status.squad,
                status.status,
                status.last_heartbeat,
                status.current_command_id,
                status.iteration_count,
                status.total_commands_processed,
                status.total_failures,
                status.session_id,
            ),
        )
        await db.commit()

    async def find_agent_status(self, agent_name: str) -> AgentStatus | None:
        """Retrieve agent status by name."""
        db = await self._ensure_db()
        async with db.execute(
            """SELECT name, squad, status, last_heartbeat, current_command_id,
                      iteration_count, total_commands_processed, total_failures,
                      session_id
               FROM agent_status WHERE name = ?""",
            (agent_name,),
        ) as cursor:
            row = await cursor.fetchone()
        if not row:
            return None
        return AgentStatus(
            name=row[0],
            squad=row[1],
            status=row[2],
            last_heartbeat=row[3],
            current_command_id=row[4],
            iteration_count=row[5],
            total_commands_processed=row[6],
            total_failures=row[7],
            session_id=row[8],
        )

    async def store_kv(self, key: str, value: dict, ttl: int = 0) -> None:
        """Store a key-value pair with optional TTL."""
        db = await self._ensure_db()
        now = datetime.now(UTC).isoformat()
        await db.execute(
            """INSERT INTO kv_store (key, value, ttl, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET
                   value = excluded.value,
                   ttl = excluded.ttl,
                   updated_at = excluded.updated_at""",
            (key, json.dumps(value), ttl, now),
        )
        await db.commit()

    async def fetch_kv(self, key: str) -> dict | None:
        """Fetch a value by key."""
        db = await self._ensure_db()
        async with db.execute("SELECT value FROM kv_store WHERE key = ?", (key,)) as cursor:
            row = await cursor.fetchone()
        if not row:
            return None
        return json.loads(row[0])

    async def save_agent_config(self, config: AgentConfig) -> None:
        """Upsert an agent configuration."""
        db = await self._ensure_db()
        now = datetime.now(UTC).isoformat()
        await db.execute(
            """INSERT INTO agent_configs
               (name, squad, model, worktree, ralph_loop_enabled,
                ralph_loop_storage, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                   squad = excluded.squad,
                   model = excluded.model,
                   worktree = excluded.worktree,
                   ralph_loop_enabled = excluded.ralph_loop_enabled,
                   ralph_loop_storage = excluded.ralph_loop_storage,
                   updated_at = excluded.updated_at""",
            (
                config.name,
                config.squad,
                config.model,
                config.worktree,
                int(config.ralph_loop_enabled),
                config.ralph_loop_storage,
                config.created_at or now,
                now,
            ),
        )
        await db.commit()

    async def delete_agent_config(self, name: str) -> bool:
        """Delete an agent configuration. Returns True if deleted."""
        db = await self._ensure_db()
        cursor = await db.execute("DELETE FROM agent_configs WHERE name = ?", (name,))
        await db.commit()
        return cursor.rowcount > 0

    async def find_agent_config(self, name: str) -> AgentConfig | None:
        """Retrieve an agent configuration by name."""
        db = await self._ensure_db()
        async with db.execute(
            """SELECT name, squad, model, worktree, ralph_loop_enabled,
                      ralph_loop_storage, created_at, updated_at
               FROM agent_configs WHERE name = ?""",
            (name,),
        ) as cursor:
            row = await cursor.fetchone()
        if not row:
            return None
        return AgentConfig(
            name=row[0],
            squad=row[1],
            model=row[2],
            worktree=row[3],
            ralph_loop_enabled=bool(row[4]),
            ralph_loop_storage=row[5],
            created_at=row[6],
            updated_at=row[7],
        )

    async def list_agent_configs(self) -> list[AgentConfig]:
        """List all agent configurations."""
        db = await self._ensure_db()
        async with db.execute(
            """SELECT name, squad, model, worktree, ralph_loop_enabled,
                      ralph_loop_storage, created_at, updated_at
               FROM agent_configs ORDER BY name"""
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            AgentConfig(
                name=row[0],
                squad=row[1],
                model=row[2],
                worktree=row[3],
                ralph_loop_enabled=bool(row[4]),
                ralph_loop_storage=row[5],
                created_at=row[6],
                updated_at=row[7],
            )
            for row in rows
        ]

    async def snapshot(self) -> None:
        """Create a database snapshot (placeholder for git-based backup)."""
        logger.info("Snapshot requested (git-commit implementation deferred to Sprint 5)")

    async def close(self) -> None:
        """Close the database connection."""
        if self._db:
            await self._db.close()
            self._db = None
