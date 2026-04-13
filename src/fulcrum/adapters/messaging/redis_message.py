"""Redis Streams-based MessagePort implementation."""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis

from fulcrum.domain.command import Command, CommandStatus
from fulcrum.ports.message_port import MessagePort

logger = logging.getLogger(__name__)

# Redis key prefixes
_STREAM_PREFIX = "fulcrum:stream:"
_STATUS_PREFIX = "fulcrum:cmd:"


class RedisMessage(MessagePort):
    """MessagePort backed by Redis Streams."""

    def __init__(self, config: dict) -> None:
        self._url: str = config.get("url", "redis://localhost:6379/0")
        self._poll_interval: float = config.get("poll_interval_ms", 500) / 1000
        self._consumer_group: str = config.get("consumer_group", "fulcrum")
        self._redis: Redis | None = None

    async def _ensure_redis(self) -> Redis:
        """Lazily open the Redis connection."""
        if self._redis is None:
            self._redis = Redis.from_url(self._url, decode_responses=True)
        return self._redis

    async def publish(self, channel: str, command: Command) -> None:
        """Add a command entry to the Redis stream for the channel."""
        r = await self._ensure_redis()
        stream_key = f"{_STREAM_PREFIX}{channel}"

        # Store command data as a stream entry
        await r.xadd(stream_key, {"data": command.to_json()})

        # Store full command state in a hash for status tracking
        cmd_key = f"{_STATUS_PREFIX}{command.id}"
        now = datetime.now(UTC).isoformat()
        await r.hset(
            cmd_key,
            mapping={
                "data": command.to_json(),
                "updated_at": now,
            },
        )
        logger.info("Published command %s to %s", command.id[:8], channel)

    async def subscribe(self, channel: str, callback: Callable[[Command], Any]) -> None:
        """Read from the Redis stream, invoking callback for each command."""
        r = await self._ensure_redis()
        stream_key = f"{_STREAM_PREFIX}{channel}"

        # Create consumer group if it doesn't exist (BUSYGROUP = already exists)
        with contextlib.suppress(Exception):
            await r.xgroup_create(stream_key, self._consumer_group, id="0", mkstream=True)

        consumer_name = f"worker-{channel}"

        while True:
            entries = await r.xreadgroup(
                groupname=self._consumer_group,
                consumername=consumer_name,
                streams={stream_key: ">"},
                count=1,
                block=int(self._poll_interval * 1000),
            )

            if entries:
                for _stream, messages in entries:
                    for msg_id, fields in messages:
                        data = fields.get("data", "{}")
                        command = Command.from_json(data)
                        command.transition_to(CommandStatus.DISPATCHED)

                        # Update status hash
                        await self._set_status(command.id, CommandStatus.DISPATCHED)

                        # Acknowledge the message
                        await r.xack(stream_key, self._consumer_group, msg_id)

                        try:
                            await callback(command)
                        except Exception:
                            logger.exception("callback error command=%s", command.id)

            await asyncio.sleep(0)  # yield to event loop

    async def update_status(
        self,
        command_id: str,
        status: CommandStatus,
        result: str | None = None,
        error: str | None = None,
    ) -> None:
        """Update the status of a command in the Redis hash."""
        r = await self._ensure_redis()
        cmd_key = f"{_STATUS_PREFIX}{command_id}"
        now = datetime.now(UTC).isoformat()

        raw = await r.hget(cmd_key, "data")
        if raw:
            cmd_data = json.loads(raw)
            cmd_data["status"] = status.value
            if result is not None:
                cmd_data["result"] = result
            if error is not None:
                cmd_data["error"] = error
            await r.hset(
                cmd_key,
                mapping={
                    "data": json.dumps(cmd_data),
                    "updated_at": now,
                },
            )
        logger.info("Updated command %s -> %s", command_id[:8], status.value)

    async def _set_status(self, command_id: str, status: CommandStatus) -> None:
        """Internal helper to update only the status field."""
        await self.update_status(command_id, status)

    async def close(self) -> None:
        """Close the Redis connection."""
        if self._redis:
            await self._redis.aclose()
            self._redis = None
