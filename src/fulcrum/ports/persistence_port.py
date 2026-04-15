"""Abstract interface for orchestration state persistence."""

from abc import ABC, abstractmethod

from fulcrum.domain.agent import AgentConfig, AgentStatus
from fulcrum.domain.command import Command


class PersistencePort(ABC):
    """Store and query orchestration state (~/.fulcrum/state.db).

    Ralph Loop memory is handled by WorkspacePort.
    """

    @abstractmethod
    async def save_command(self, command: Command) -> None:
        """Persist a command."""
        ...

    @abstractmethod
    async def find_command(self, command_id: str) -> Command | None:
        """Retrieve a command by ID."""
        ...

    @abstractmethod
    async def save_agent_status(self, status: AgentStatus) -> None:
        """Persist agent runtime status."""
        ...

    @abstractmethod
    async def find_agent_status(self, agent_name: str) -> AgentStatus | None:
        """Retrieve agent status by name."""
        ...

    @abstractmethod
    async def store_kv(self, key: str, value: dict, ttl: int = 0) -> None:
        """Store a key-value pair with optional TTL."""
        ...

    @abstractmethod
    async def fetch_kv(self, key: str) -> dict | None:
        """Fetch a value by key."""
        ...

    @abstractmethod
    async def save_agent_config(self, config: AgentConfig) -> None:
        """Persist an agent configuration (upsert)."""
        ...

    @abstractmethod
    async def delete_agent_config(self, name: str) -> bool:
        """Delete an agent configuration. Returns True if deleted."""
        ...

    @abstractmethod
    async def find_agent_config(self, name: str) -> AgentConfig | None:
        """Retrieve an agent configuration by name."""
        ...

    @abstractmethod
    async def list_agent_configs(self) -> list[AgentConfig]:
        """List all agent configurations."""
        ...

    @abstractmethod
    async def snapshot(self) -> None:
        """Create a snapshot of the current state."""
        ...
