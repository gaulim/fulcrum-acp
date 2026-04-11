"""Integration tests for SQLiteMessage adapter."""

import asyncio

from fulcrum.adapters.messaging.sqlite_message import SQLiteMessage
from fulcrum.domain.command import Command, CommandStatus


class TestSQLiteMessagePublish:
    async def test_publish_inserts_command(self, sqlite_config: dict) -> None:
        msg = SQLiteMessage(sqlite_config)
        try:
            cmd = Command.create("agent-1", "hello")
            await msg.publish("agent:agent-1", cmd)

            await msg.update_status(cmd.id, CommandStatus.DONE, result="ok")

            db = await msg._ensure_db()
            async with db.execute(
                "SELECT status, result FROM commands WHERE id = ?", (cmd.id,)
            ) as cursor:
                row = await cursor.fetchone()
            assert row is not None
            assert row[0] == "DONE"
            assert row[1] == "ok"
        finally:
            await msg.close()


class TestSQLiteMessageSubscribe:
    async def test_subscribe_picks_up_pending_command(self, sqlite_config: dict) -> None:
        msg = SQLiteMessage(sqlite_config)
        try:
            cmd = Command.create("agent-1", "do work")
            await msg.publish("agent:agent-1", cmd)

            received: list[Command] = []

            async def callback(c: Command) -> None:
                received.append(c)

            # Run subscribe in background, cancel after first delivery
            task = asyncio.create_task(msg.subscribe("agent:agent-1", callback))
            await asyncio.sleep(0.2)
            task.cancel()

            assert len(received) == 1
            assert received[0].id == cmd.id
            assert received[0].status == CommandStatus.DISPATCHED
        finally:
            await msg.close()
