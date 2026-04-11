"""Tests for FileWorkspace adapter."""

from pathlib import Path

import pytest

from fulcrum.adapters.workspace.file_workspace import FileWorkspace


@pytest.fixture
def external_workspace(tmp_path: Path) -> FileWorkspace:
    """Create a FileWorkspace in external mode using tmp_path as home."""
    ws = FileWorkspace.__new__(FileWorkspace)
    ws._base = tmp_path / "workspaces" / "test-agent"
    ws._agent_name = "test-agent"
    return ws


@pytest.fixture
def worktree_workspace(tmp_path: Path) -> FileWorkspace:
    """Create a FileWorkspace in worktree mode."""
    ws = FileWorkspace(agent_name="test-agent", storage="worktree", worktree=str(tmp_path))
    return ws


class TestInit:
    def test_external_mode_sets_home_path(self) -> None:
        ws = FileWorkspace(agent_name="bot-1", storage="external")
        expected = Path.home() / ".fulcrum" / "workspaces" / "bot-1"
        assert ws.base_path == expected

    def test_worktree_mode_sets_worktree_path(self, tmp_path: Path) -> None:
        ws = FileWorkspace(agent_name="bot-1", storage="worktree", worktree=str(tmp_path))
        assert ws.base_path == tmp_path / ".fulcrum"

    def test_invalid_storage_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="Unknown storage mode"):
            FileWorkspace(agent_name="bot-1", storage="cloud")


class TestProgress:
    @pytest.mark.asyncio
    async def test_save_and_load_progress(self, external_workspace: FileWorkspace) -> None:
        data = {"step": 3, "status": "running"}
        await external_workspace.save_progress(data)
        result = await external_workspace.load_progress()
        assert result == data

    @pytest.mark.asyncio
    async def test_load_progress_returns_none_when_empty(
        self, external_workspace: FileWorkspace
    ) -> None:
        result = await external_workspace.load_progress()
        assert result is None


class TestTasks:
    @pytest.mark.asyncio
    async def test_save_and_load_tasks(self, external_workspace: FileWorkspace) -> None:
        tasks = [{"id": 1, "title": "fix bug"}, {"id": 2, "title": "add feature"}]
        await external_workspace.save_tasks(tasks)
        result = await external_workspace.load_tasks()
        assert result == tasks

    @pytest.mark.asyncio
    async def test_load_tasks_returns_empty_list_when_missing(
        self, external_workspace: FileWorkspace
    ) -> None:
        result = await external_workspace.load_tasks()
        assert result == []


class TestCheckpoint:
    @pytest.mark.asyncio
    async def test_save_and_load_checkpoint(self, external_workspace: FileWorkspace) -> None:
        data = {"progress": {"step": 5}, "tasks": []}
        await external_workspace.save_checkpoint(3, data)
        result = await external_workspace.load_latest_checkpoint()
        assert result == data

    @pytest.mark.asyncio
    async def test_load_latest_returns_most_recent(self, external_workspace: FileWorkspace) -> None:
        await external_workspace.save_checkpoint(1, {"v": 1})
        await external_workspace.save_checkpoint(5, {"v": 5})
        await external_workspace.save_checkpoint(3, {"v": 3})
        # Sorted by filename, checkpoint-0005 is the latest
        result = await external_workspace.load_latest_checkpoint()
        assert result == {"v": 5}

    @pytest.mark.asyncio
    async def test_load_latest_returns_none_when_empty(
        self, external_workspace: FileWorkspace
    ) -> None:
        result = await external_workspace.load_latest_checkpoint()
        assert result is None


class TestIteration:
    @pytest.mark.asyncio
    async def test_get_iteration_count_default_zero(
        self, external_workspace: FileWorkspace
    ) -> None:
        result = await external_workspace.get_iteration_count()
        assert result == 0

    @pytest.mark.asyncio
    async def test_set_and_get_iteration_count(self, external_workspace: FileWorkspace) -> None:
        await external_workspace.set_iteration_count(7)
        result = await external_workspace.get_iteration_count()
        assert result == 7

    @pytest.mark.asyncio
    async def test_reset_iteration_count(self, external_workspace: FileWorkspace) -> None:
        await external_workspace.set_iteration_count(10)
        await external_workspace.set_iteration_count(0)
        result = await external_workspace.get_iteration_count()
        assert result == 0


class TestWorktreeMode:
    @pytest.mark.asyncio
    async def test_worktree_mode_writes_to_correct_path(
        self, worktree_workspace: FileWorkspace, tmp_path: Path
    ) -> None:
        await worktree_workspace.save_progress({"step": 1})
        assert (tmp_path / ".fulcrum" / "progress.json").exists()
