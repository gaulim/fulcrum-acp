"""Domain events emitted during command lifecycle."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CommandDispatched:
    """Emitted when a command is dispatched to an agent."""

    command_id: str
    target_agent: str
    trace_id: str


@dataclass(frozen=True)
class AgentCrashed:
    """Emitted when an agent becomes unreachable."""

    agent_name: str
    error: str


@dataclass(frozen=True)
class CommandCompleted:
    """Emitted when a command finishes execution."""

    command_id: str
    result: str
