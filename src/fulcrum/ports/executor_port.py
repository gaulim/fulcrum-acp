"""Abstract interface for command execution."""

from abc import ABC, abstractmethod

from fulcrum.domain.command import Command


class ExecutorPort(ABC):
    """Execute a command. Who executes is not our concern."""

    @abstractmethod
    async def execute(self, command: Command) -> str:
        """Execute the command and return the result string."""
        ...
