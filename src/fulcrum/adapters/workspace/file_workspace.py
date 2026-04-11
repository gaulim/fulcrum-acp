"""File-based WorkspacePort implementation for Ralph Loop memory."""

import json
import logging
from pathlib import Path

import aiofiles

from fulcrum.ports.workspace_port import WorkspacePort

logger = logging.getLogger(__name__)

_PROGRESS_FILE = "progress.json"
_TASKS_FILE = "tasks.json"
_ITERATION_FILE = "iteration.json"
_CHECKPOINTS_DIR = "checkpoints"


class FileWorkspace(WorkspacePort):
    """Read/write Ralph Loop memory as JSON files on the filesystem.

    Supports two storage modes:
    - external: ~/.fulcrum/workspaces/{agent-name}/
    - worktree: {worktree}/.fulcrum/
    """

    def __init__(self, agent_name: str, storage: str, worktree: str = ".") -> None:
        """Initialize FileWorkspace.

        Args:
            agent_name: Name of the agent this workspace belongs to.
            storage: Storage mode — "external" or "worktree".
            worktree: Path to the agent's worktree (used in worktree mode).

        Raises:
            ValueError: If storage mode is not "external" or "worktree".
        """
        if storage not in ("external", "worktree"):
            raise ValueError(f"Unknown storage mode: {storage}")

        if storage == "external":
            self._base = Path.home() / ".fulcrum" / "workspaces" / agent_name
        else:
            self._base = Path(worktree).expanduser() / ".fulcrum"

        self._agent_name = agent_name
        logger.info("workspace agent=%s base=%s", agent_name, self._base)

    @property
    def base_path(self) -> Path:
        """Return the base directory for this workspace."""
        return self._base

    async def _ensure_dir(self, path: Path) -> None:
        """Create directory if it does not exist."""
        path.mkdir(parents=True, exist_ok=True)

    async def _write_json(self, filename: str, data: object) -> None:
        """Write data as JSON to a file under the base directory."""
        await self._ensure_dir(self._base)
        filepath = self._base / filename
        async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
            await f.write(json.dumps(data, ensure_ascii=False, indent=2))

    async def _read_json(self, filename: str) -> object | None:
        """Read JSON from a file under the base directory.

        Returns:
            Parsed JSON data, or None if the file does not exist.
        """
        filepath = self._base / filename
        if not filepath.exists():
            return None
        async with aiofiles.open(filepath, encoding="utf-8") as f:
            content = await f.read()
        return json.loads(content)

    async def save_progress(self, progress: dict) -> None:
        """Save current progress state (progress.json)."""
        await self._write_json(_PROGRESS_FILE, progress)

    async def load_progress(self) -> dict | None:
        """Load last progress state."""
        result = await self._read_json(_PROGRESS_FILE)
        return result if isinstance(result, dict) else None

    async def save_tasks(self, tasks: list[dict]) -> None:
        """Save task list (tasks.json)."""
        await self._write_json(_TASKS_FILE, tasks)

    async def load_tasks(self) -> list[dict]:
        """Load task list."""
        result = await self._read_json(_TASKS_FILE)
        return result if isinstance(result, list) else []

    async def save_checkpoint(self, iteration: int, data: dict) -> None:
        """Save checkpoint snapshot (checkpoints/checkpoint-NNN.json)."""
        cp_dir = self._base / _CHECKPOINTS_DIR
        await self._ensure_dir(cp_dir)
        filename = f"{_CHECKPOINTS_DIR}/checkpoint-{iteration:04d}.json"
        await self._write_json(filename, data)
        logger.info("checkpoint saved agent=%s iteration=%d", self._agent_name, iteration)

    async def load_latest_checkpoint(self) -> dict | None:
        """Load the most recent checkpoint."""
        cp_dir = self._base / _CHECKPOINTS_DIR
        if not cp_dir.exists():
            return None
        files = sorted(cp_dir.glob("checkpoint-*.json"))
        if not files:
            return None
        async with aiofiles.open(files[-1], encoding="utf-8") as f:
            content = await f.read()
        return json.loads(content)

    async def get_iteration_count(self) -> int:
        """Get current iteration count."""
        result = await self._read_json(_ITERATION_FILE)
        if isinstance(result, dict):
            return result.get("count", 0)
        return 0

    async def set_iteration_count(self, count: int) -> None:
        """Set iteration count."""
        await self._write_json(_ITERATION_FILE, {"count": count})
