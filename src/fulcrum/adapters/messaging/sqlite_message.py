"""SQLite-based MessagePort implementation using polling."""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from fulcrum.adapters.schema import SCHEMA
from fulcrum.domain.command import Command, CommandStatus
from fulcrum.ports.message_port import MessagePort

logger = logging.getLogger(__name__)


class SQLiteMessage(MessagePort):
    """MessagePort backed by SQLite with polling-based subscribe."""

    def __init__(self, config: dict) -> None:
        self._db_path: str = config["path"]
        self._poll_interval: float = config.get("poll_interval_ms", 500) / 1000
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

    async def publish(self, channel: str, command: Command) -> None:
        """Insert a command row into the commands table."""
        db = await self._ensure_db()
        now = datetime.now(UTC).isoformat()
        await db.execute(
            """INSERT INTO commands
               (id, target_agent, payload, status, created_at, trace_id,
                result, error, retry_count, max_retries, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   status = excluded.status,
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
        logger.info("Published command %s to %s", command.id[:8], channel)

    async def subscribe(self, channel: str, callback: Callable[[Command], Any]) -> None:
        """Poll for PENDING commands targeting the channel's agent."""
        # channel format: "agent:{agent_name}"
        agent_name = channel.removeprefix("agent:")
        db = await self._ensure_db()

        while True:
            async with db.execute(
                """SELECT id, target_agent, payload, status, created_at, trace_id,
                          result, error, retry_count, max_retries
                   FROM commands
                   WHERE target_agent = ? AND status = 'PENDING'
                   ORDER BY created_at ASC
                   LIMIT 1""",
                (agent_name,),
            ) as cursor:
                row = await cursor.fetchone()

            if row:
                command = Command(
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
                now = datetime.now(UTC).isoformat()
                await db.execute(
                    "UPDATE commands SET status = ?, updated_at = ? WHERE id = ?",
                    (CommandStatus.DISPATCHED.value, now, command.id),
                )
                await db.commit()
                command.transition_to(CommandStatus.DISPATCHED)
                try:
                    await callback(command)
                except Exception:
                    logger.exception("callback error command=%s", command.id)

            await asyncio.sleep(self._poll_interval)

    async def update_status(
        self,
        command_id: str,
        status: CommandStatus,
        result: str | None = None,
        error: str | None = None,
    ) -> None:
        """Update the status of a command in the database."""
        db = await self._ensure_db()
        now = datetime.now(UTC).isoformat()
        await db.execute(
            """UPDATE commands
               SET status = ?, result = ?, error = ?, updated_at = ?
               WHERE id = ?""",
            (status.value, result, error, now, command_id),
        )
        await db.commit()
        logger.info("Updated command %s → %s", command_id[:8], status.value)

    async def close(self) -> None:
        """Close the database connection."""
        if self._db:
            await self._db.close()
            self._db = None
