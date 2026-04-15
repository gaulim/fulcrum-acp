"""Abstract interface for command execution."""

from abc import ABC, abstractmethod

from fulcrum.domain.command import Command


class ExecutorPort(ABC):
    """Execute a command. Who executes is not our concern."""

    @abstractmethod
    async def execute(self, command: Command) -> str:
        """Execute the command and return the result string."""
        ...

    async def reset_session(self, agent_name: str) -> None:  # noqa: B027
        """Reset session state for the given agent.

        Called by Ralph Loop on intentional context reset.
        Default implementation is a no-op for executors without session state.
        """
