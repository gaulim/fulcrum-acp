"""Abstract interface for message publishing and subscribing."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from fulcrum.domain.command import Command, CommandStatus


class MessagePort(ABC):
    """Send and receive messages. How is not our concern."""

    @abstractmethod
    async def publish(self, channel: str, command: Command) -> None:
        """Publish a command to the given channel."""
        ...

    @abstractmethod
    async def subscribe(self, channel: str, callback: Callable[[Command], Any]) -> None:
        """Subscribe to a channel, invoking callback on each incoming command."""
        ...

    @abstractmethod
    async def update_status(
        self,
        command_id: str,
        status: CommandStatus,
        result: str | None = None,
        error: str | None = None,
    ) -> None:
        """Update the status of a command."""
        ...
