"""Tests for OrchestrateAgent use case — mocks for all ports."""

from unittest.mock import AsyncMock

import pytest

from fulcrum.domain.command import Command, CommandStatus
from fulcrum.domain.exceptions import ExecutionError, ExecutionTimeout, SupervisorError
from fulcrum.ports.executor_port import ExecutorPort
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.orchestrate import OrchestrateAgent


@pytest.fixture
def message_port() -> AsyncMock:
    mock = AsyncMock(spec=MessagePort)
    return mock


@pytest.fixture
def persistence_port() -> AsyncMock:
    mock = AsyncMock(spec=PersistencePort)
    return mock


@pytest.fixture
def executor_port() -> AsyncMock:
    mock = AsyncMock(spec=ExecutorPort)
    return mock


@pytest.fixture
def orchestrator(
    message_port: AsyncMock,
    executor_port: AsyncMock,
    persistence_port: AsyncMock,
) -> OrchestrateAgent:
    return OrchestrateAgent(message_port, executor_port, persistence_port)


@pytest.fixture
def dispatched_command() -> Command:
    """Create a command in DISPATCHED state (ready to be handled)."""
    cmd = Command.create("agent-1", "analyze project")
    cmd.transition_to(CommandStatus.DISPATCHED)
    return cmd


class TestHandleCommandSuccess:
    @pytest.mark.asyncio
    async def test_transitions_to_done(
        self,
        orchestrator: OrchestrateAgent,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.return_value = '{"result": "ok"}'
        await orchestrator.handle_command(dispatched_command)
        assert dispatched_command.status == CommandStatus.DONE

    @pytest.mark.asyncio
    async def test_persists_before_execution(
        self,
        orchestrator: OrchestrateAgent,
        persistence_port: AsyncMock,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.return_value = '{"result": "ok"}'
        await orchestrator.handle_command(dispatched_command)
        # save_command called at least twice: before execution + after completion
        assert persistence_port.save_command.call_count >= 2

    @pytest.mark.asyncio
    async def test_reports_done_to_message_port(
        self,
        orchestrator: OrchestrateAgent,
        message_port: AsyncMock,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.return_value = '{"result": "ok"}'
        await orchestrator.handle_command(dispatched_command)

        # Should have update_status calls for RUNNING and DONE
        calls = message_port.update_status.call_args_list
        assert len(calls) == 2
        assert calls[0][0][1] == CommandStatus.RUNNING
        assert calls[1][0][1] == CommandStatus.DONE

    @pytest.mark.asyncio
    async def test_stores_result_on_command(
        self,
        orchestrator: OrchestrateAgent,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.return_value = '{"result": "ok"}'
        await orchestrator.handle_command(dispatched_command)
        assert dispatched_command.result == '{"result": "ok"}'


class TestHandleCommandFailure:
    @pytest.mark.asyncio
    async def test_transitions_to_failed_on_execution_error(
        self,
        orchestrator: OrchestrateAgent,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.side_effect = ExecutionError("boom")
        await orchestrator.handle_command(dispatched_command)
        assert dispatched_command.status == CommandStatus.FAILED

    @pytest.mark.asyncio
    async def test_transitions_to_failed_on_timeout(
        self,
        orchestrator: OrchestrateAgent,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.side_effect = ExecutionTimeout("timed out")
        await orchestrator.handle_command(dispatched_command)
        assert dispatched_command.status == CommandStatus.FAILED

    @pytest.mark.asyncio
    async def test_reports_failure_to_message_port(
        self,
        orchestrator: OrchestrateAgent,
        message_port: AsyncMock,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.side_effect = ExecutionError("boom")
        await orchestrator.handle_command(dispatched_command)

        calls = message_port.update_status.call_args_list
        assert len(calls) == 2
        assert calls[1][0][1] == CommandStatus.FAILED
        assert calls[1][1]["error"] == "boom"

    @pytest.mark.asyncio
    async def test_persists_failed_command(
        self,
        orchestrator: OrchestrateAgent,
        persistence_port: AsyncMock,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.side_effect = ExecutionError("boom")
        await orchestrator.handle_command(dispatched_command)
        # Persisted before and after failure
        assert persistence_port.save_command.call_count >= 2

    @pytest.mark.asyncio
    async def test_stores_error_on_command(
        self,
        orchestrator: OrchestrateAgent,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.side_effect = ExecutionError("boom")
        await orchestrator.handle_command(dispatched_command)
        assert dispatched_command.error == "boom"

    @pytest.mark.asyncio
    async def test_transitions_to_failed_on_supervisor_error(
        self,
        orchestrator: OrchestrateAgent,
        executor_port: AsyncMock,
        dispatched_command: Command,
    ) -> None:
        executor_port.execute.side_effect = SupervisorError("agent not registered: x")
        await orchestrator.handle_command(dispatched_command)
        assert dispatched_command.status == CommandStatus.FAILED
        assert dispatched_command.error == "agent not registered: x"
