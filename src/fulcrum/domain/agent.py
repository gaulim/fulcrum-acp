"""Agent and Squad entities."""

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass
class AgentConfig:
    """Persistent agent configuration stored in SQLite."""

    name: str
    squad: str = "default"
    model: str = "sonnet"
    worktree: str = "."
    ralph_loop_enabled: bool = False
    ralph_loop_storage: str = "external"
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def create(
        cls,
        name: str,
        *,
        squad: str = "default",
        model: str = "sonnet",
        worktree: str = ".",
        ralph_loop_enabled: bool = False,
        ralph_loop_storage: str = "external",
    ) -> AgentConfig:
        now = datetime.now(UTC).isoformat()
        return cls(
            name=name,
            squad=squad,
            model=model,
            worktree=worktree,
            ralph_loop_enabled=ralph_loop_enabled,
            ralph_loop_storage=ralph_loop_storage,
            created_at=now,
            updated_at=now,
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "squad": self.squad,
            "model": self.model,
            "worktree": self.worktree,
            "ralph_loop_enabled": self.ralph_loop_enabled,
            "ralph_loop_storage": self.ralph_loop_storage,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> AgentConfig:
        return cls(
            name=data["name"],
            squad=data.get("squad", "default"),
            model=data.get("model", "sonnet"),
            worktree=data.get("worktree", "."),
            ralph_loop_enabled=bool(data.get("ralph_loop_enabled", False)),
            ralph_loop_storage=data.get("ralph_loop_storage", "external"),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )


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
