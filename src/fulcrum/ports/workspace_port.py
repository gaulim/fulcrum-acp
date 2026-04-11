"""Abstract interface for Ralph Loop agent workspace memory."""

from abc import ABC, abstractmethod


class WorkspacePort(ABC):
    """Read and write Ralph Loop memory for an agent.

    Storage mode determines the base path:
    - external: ~/.fulcrum/workspaces/{agent-name}/
    - worktree: {worktree}/.fulcrum/

    Separate from PersistencePort (orchestration state).
    """

    @abstractmethod
    async def save_progress(self, progress: dict) -> None:
        """Save current progress state (progress.json)."""
        ...

    @abstractmethod
    async def load_progress(self) -> dict | None:
        """Load last progress state."""
        ...

    @abstractmethod
    async def save_tasks(self, tasks: list[dict]) -> None:
        """Save task list (tasks.json)."""
        ...

    @abstractmethod
    async def load_tasks(self) -> list[dict]:
        """Load task list."""
        ...

    @abstractmethod
    async def save_checkpoint(self, iteration: int, data: dict) -> None:
        """Save checkpoint snapshot (checkpoints/checkpoint-NNN.json)."""
        ...

    @abstractmethod
    async def load_latest_checkpoint(self) -> dict | None:
        """Load the most recent checkpoint."""
        ...

    @abstractmethod
    async def get_iteration_count(self) -> int:
        """Get current iteration count."""
        ...

    @abstractmethod
    async def set_iteration_count(self, count: int) -> None:
        """Set iteration count."""
        ...
