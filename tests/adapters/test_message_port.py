"""Dual-adapter tests — same test suite runs against SQLite and Redis MessagePort."""

import asyncio
import contextlib
from collections.abc import AsyncIterator

import fakeredis.aioredis
import pytest

from fulcrum.adapters.messaging.redis_message import RedisMessage
from fulcrum.adapters.messaging.sqlite_message import SQLiteMessage
from fulcrum.domain.command import Command, CommandStatus
from fulcrum.ports.message_port import MessagePort

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
async def sqlite_msg(sqlite_config: dict) -> AsyncIterator[SQLiteMessage]:
    """Provide a SQLiteMessage instance for testing."""
    msg = SQLiteMessage(sqlite_config)
    yield msg
    await msg.close()


@pytest.fixture
async def redis_msg() -> AsyncIterator[RedisMessage]:
    """Provide a RedisMessage backed by fakeredis for testing."""
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    msg = RedisMessage({"url": "redis://localhost", "poll_interval_ms": 50})
    msg._redis = fake  # inject fake connection
    yield msg
    await msg.close()


@pytest.fixture(params=["sqlite", "redis"])
async def message_port(
    request: pytest.FixtureRequest,
    sqlite_msg: SQLiteMessage,
    redis_msg: RedisMessage,
) -> MessagePort:
    """Parametrized fixture returning each MessagePort adapter."""
    if request.param == "sqlite":
        return sqlite_msg
    return redis_msg


# ---------------------------------------------------------------------------
# Publish + update_status
# ---------------------------------------------------------------------------


class TestPublishAndStatus:
    async def test_publish_then_update_status(self, message_port: MessagePort) -> None:
        cmd = Command.create("agent-1", "hello")
        await message_port.publish("agent:agent-1", cmd)
        await message_port.update_status(cmd.id, CommandStatus.DONE, result="ok")

    async def test_update_status_with_error(self, message_port: MessagePort) -> None:
        cmd = Command.create("agent-1", "fail task")
        await message_port.publish("agent:agent-1", cmd)
        await message_port.update_status(cmd.id, CommandStatus.FAILED, error="something broke")


# ---------------------------------------------------------------------------
# Subscribe
# ---------------------------------------------------------------------------


class TestSubscribe:
    async def test_subscribe_delivers_pending_command(self, message_port: MessagePort) -> None:
        cmd = Command.create("agent-1", "do work")
        await message_port.publish("agent:agent-1", cmd)

        received: list[Command] = []

        async def callback(c: Command) -> None:
            received.append(c)

        task = asyncio.create_task(message_port.subscribe("agent:agent-1", callback))
        await asyncio.sleep(0.3)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

        assert len(received) == 1
        assert received[0].id == cmd.id
        assert received[0].status == CommandStatus.DISPATCHED

    async def test_subscribe_ignores_other_agents(self, message_port: MessagePort) -> None:
        cmd = Command.create("agent-2", "not for me")
        await message_port.publish("agent:agent-2", cmd)

        received: list[Command] = []

        async def callback(c: Command) -> None:
            received.append(c)

        task = asyncio.create_task(message_port.subscribe("agent:agent-1", callback))
        await asyncio.sleep(0.3)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

        assert len(received) == 0


# ---------------------------------------------------------------------------
# Close idempotence
# ---------------------------------------------------------------------------


class TestClose:
    async def test_close_is_idempotent(self, message_port: MessagePort) -> None:
        await message_port.close()
        await message_port.close()  # should not raise
