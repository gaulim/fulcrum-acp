"""Tests for RecoverAgent use case."""

from unittest.mock import AsyncMock

import pytest

from fulcrum.ports.executor_port import ExecutorPort
from fulcrum.ports.workspace_port import WorkspacePort
from fulcrum.use_cases.recover import RecoverAgent


@pytest.fixture
def workspace() -> AsyncMock:
    mock = AsyncMock(spec=WorkspacePort)
    mock.get_iteration_count.return_value = 0
    mock.load_progress.return_value = {"step": 3}
    mock.load_tasks.return_value = [{"id": 1}]
    return mock


@pytest.fixture
def executor() -> AsyncMock:
    return AsyncMock(spec=ExecutorPort)


@pytest.fixture
def recover(workspace: AsyncMock) -> RecoverAgent:
    return RecoverAgent(workspace)


@pytest.fixture
def recover_with_executor(workspace: AsyncMock, executor: AsyncMock) -> RecoverAgent:
    return RecoverAgent(workspace, executor=executor)


@pytest.fixture
def agent_config_enabled() -> dict:
    return {
        "name": "test-agent",
        "ralph_loop": {
            "enabled": True,
            "reset_after_iterations": 3,
        },
    }


@pytest.fixture
def agent_config_disabled() -> dict:
    return {
        "name": "test-agent",
        "ralph_loop": {
            "enabled": False,
        },
    }


class TestCheckpointIfNeeded:
    @pytest.mark.asyncio
    async def test_increments_iteration(
        self, recover: RecoverAgent, workspace: AsyncMock, agent_config_enabled: dict
    ) -> None:
        workspace.get_iteration_count.return_value = 0
        await recover.checkpoint_if_needed(agent_config_enabled)
        workspace.set_iteration_count.assert_called_with(1)

    @pytest.mark.asyncio
    async def test_no_checkpoint_below_threshold(
        self, recover: RecoverAgent, workspace: AsyncMock, agent_config_enabled: dict
    ) -> None:
        workspace.get_iteration_count.return_value = 0
        result = await recover.checkpoint_if_needed(agent_config_enabled)
        assert result is False
        workspace.save_checkpoint.assert_not_called()

    @pytest.mark.asyncio
    async def test_checkpoint_at_threshold(
        self, recover: RecoverAgent, workspace: AsyncMock, agent_config_enabled: dict
    ) -> None:
        workspace.get_iteration_count.return_value = 2  # +1 = 3 = threshold
        result = await recover.checkpoint_if_needed(agent_config_enabled)
        assert result is True
        workspace.save_checkpoint.assert_called_once()
        # Iteration should be reset to 0
        workspace.set_iteration_count.assert_called_with(0)

    @pytest.mark.asyncio
    async def test_checkpoint_above_threshold(
        self, recover: RecoverAgent, workspace: AsyncMock, agent_config_enabled: dict
    ) -> None:
        workspace.get_iteration_count.return_value = 5  # +1 = 6 > 3
        result = await recover.checkpoint_if_needed(agent_config_enabled)
        assert result is True

    @pytest.mark.asyncio
    async def test_disabled_ralph_loop_skips(
        self, recover: RecoverAgent, workspace: AsyncMock, agent_config_disabled: dict
    ) -> None:
        result = await recover.checkpoint_if_needed(agent_config_disabled)
        assert result is False
        workspace.get_iteration_count.assert_not_called()

    @pytest.mark.asyncio
    async def test_missing_ralph_loop_config_skips(
        self, recover: RecoverAgent, workspace: AsyncMock
    ) -> None:
        result = await recover.checkpoint_if_needed({"name": "test"})
        assert result is False

    @pytest.mark.asyncio
    async def test_checkpoint_includes_progress_and_tasks(
        self, recover: RecoverAgent, workspace: AsyncMock, agent_config_enabled: dict
    ) -> None:
        workspace.get_iteration_count.return_value = 2
        await recover.checkpoint_if_needed(agent_config_enabled)
        call_args = workspace.save_checkpoint.call_args
        assert call_args[0][0] == 3  # iteration
        data = call_args[0][1]
        assert data["progress"] == {"step": 3}
        assert data["tasks"] == [{"id": 1}]


class TestCheckpointResetsSession:
    @pytest.mark.asyncio
    async def test_checkpoint_calls_reset_session(
        self,
        recover_with_executor: RecoverAgent,
        workspace: AsyncMock,
        executor: AsyncMock,
        agent_config_enabled: dict,
    ) -> None:
        workspace.get_iteration_count.return_value = 2  # +1 = 3 = threshold
        await recover_with_executor.checkpoint_if_needed(agent_config_enabled)
        executor.reset_session.assert_called_once_with("test-agent")

    @pytest.mark.asyncio
    async def test_no_reset_below_threshold(
        self,
        recover_with_executor: RecoverAgent,
        workspace: AsyncMock,
        executor: AsyncMock,
        agent_config_enabled: dict,
    ) -> None:
        workspace.get_iteration_count.return_value = 0
        await recover_with_executor.checkpoint_if_needed(agent_config_enabled)
        executor.reset_session.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_reset_without_executor(
        self,
        recover: RecoverAgent,
        workspace: AsyncMock,
        agent_config_enabled: dict,
    ) -> None:
        workspace.get_iteration_count.return_value = 2
        result = await recover.checkpoint_if_needed(agent_config_enabled)
        assert result is True  # checkpoint still created


class TestRestoreFromCheckpoint:
    @pytest.mark.asyncio
    async def test_returns_checkpoint_data(
        self, recover: RecoverAgent, workspace: AsyncMock
    ) -> None:
        workspace.load_latest_checkpoint.return_value = {"progress": {"step": 5}}
        result = await recover.restore_from_checkpoint()
        assert result == {"progress": {"step": 5}}

    @pytest.mark.asyncio
    async def test_returns_none_when_no_checkpoint(
        self, recover: RecoverAgent, workspace: AsyncMock
    ) -> None:
        workspace.load_latest_checkpoint.return_value = None
        result = await recover.restore_from_checkpoint()
        assert result is None
