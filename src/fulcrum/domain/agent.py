"""Agent and Squad entities."""

from dataclasses import dataclass


@dataclass
class AgentStatus:
    """Runtime status of a single agent."""

    name: str
    squad: str
    status: str  # IDLE | RUNNING | UNREACHABLE
    last_heartbeat: str  # ISO 8601
    current_command_id: str | None
    iteration_count: int
    total_commands_processed: int
    total_failures: int
    session_id: str | None = None
