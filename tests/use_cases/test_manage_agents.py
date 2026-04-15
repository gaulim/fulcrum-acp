"""Tests for ManageAgents use case."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from fulcrum.adapters.executor.supervisor import Supervisor
from fulcrum.domain.agent import AgentConfig
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.manage_agents import ManageAgents
from fulcrum.use_cases.observe import ObserveAgents
from fulcrum.use_cases.orchestrate import OrchestrateAgent


@pytest.fixture
def persistence() -> AsyncMock:
    return AsyncMock(spec=PersistencePort)


@pytest.fixture
def supervisor() -> MagicMock:
    sup = MagicMock(spec=Supervisor)
    sup.register = MagicMock()
    sup.unregister = MagicMock()
    return sup


@pytest.fixture
def observer(persistence: AsyncMock) -> ObserveAgents:
    return ObserveAgents(persistence)


@pytest.fixture
def message_port() -> AsyncMock:
    return AsyncMock(spec=MessagePort)


@pytest.fixture
def dispatch(message_port: AsyncMock, persistence: AsyncMock) -> DispatchCommand:
    return DispatchCommand(message_port, persistence)


@pytest.fixture
def orchestrate() -> AsyncMock:
    return AsyncMock(spec=OrchestrateAgent)


@pytest.fixture
def manage(
    persistence: AsyncMock,
    supervisor: MagicMock,
    observer: ObserveAgents,
    message_port: AsyncMock,
    dispatch: DispatchCommand,
    orchestrate: AsyncMock,
) -> ManageAgents:
    return ManageAgents(
        persistence=persistence,
        supervisor=supervisor,
        observer=observer,
        message_port=message_port,
        dispatch=dispatch,
        orchestrate=orchestrate,
    )


class TestAddAgent:
    @pytest.mark.asyncio
    async def test_add_persists_config(self, manage: ManageAgents, persistence: AsyncMock) -> None:
        config = AgentConfig.create(name="alpha", squad="team-a")
        with patch("fulcrum.use_cases.manage_agents.ClaudeCodeExecutor"):
            await manage.add_agent(config)
        persistence.save_agent_config.assert_called_once_with(config)

    @pytest.mark.asyncio
    async def test_add_registers_in_supervisor(
        self, manage: ManageAgents, supervisor: MagicMock
    ) -> None:
        config = AgentConfig.create(name="alpha")
        with patch("fulcrum.use_cases.manage_agents.ClaudeCodeExecutor"):
            await manage.add_agent(config)
        supervisor.register.assert_called_once()
        call_args = supervisor.register.call_args
        assert call_args[0][0] == "alpha"

    @pytest.mark.asyncio
    async def test_add_registers_in_observer(
        self, manage: ManageAgents, observer: ObserveAgents
    ) -> None:
        config = AgentConfig.create(name="alpha")
        with patch("fulcrum.use_cases.manage_agents.ClaudeCodeExecutor"):
            await manage.add_agent(config)
        assert "alpha" in observer._agent_names

    @pytest.mark.asyncio
    async def test_add_registers_in_dispatch(
        self, manage: ManageAgents, dispatch: DispatchCommand
    ) -> None:
        config = AgentConfig.create(name="alpha")
        with patch("fulcrum.use_cases.manage_agents.ClaudeCodeExecutor"):
            await manage.add_agent(config)
        assert "alpha" in dispatch._known_agents

    @pytest.mark.asyncio
    async def test_add_creates_subscribe_task(
        self, manage: ManageAgents, message_port: AsyncMock
    ) -> None:
        config = AgentConfig.create(name="alpha")
        with patch("fulcrum.use_cases.manage_agents.ClaudeCodeExecutor"):
            await manage.add_agent(config)
        assert "alpha" in manage._subscribe_tasks
        message_port.subscribe.assert_called_once()


class TestRemoveAgent:
    @pytest.mark.asyncio
    async def test_remove_deletes_from_db(
        self, manage: ManageAgents, persistence: AsyncMock
    ) -> None:
        persistence.delete_agent_config.return_value = True
        result = await manage.remove_agent("alpha")
        assert result is True
        persistence.delete_agent_config.assert_called_once_with("alpha")

    @pytest.mark.asyncio
    async def test_remove_unregisters_from_supervisor(
        self, manage: ManageAgents, supervisor: MagicMock, persistence: AsyncMock
    ) -> None:
        persistence.delete_agent_config.return_value = True
        await manage.remove_agent("alpha")
        supervisor.unregister.assert_called_once_with("alpha")

    @pytest.mark.asyncio
    async def test_remove_unregisters_from_dispatch(
        self, manage: ManageAgents, dispatch: DispatchCommand, persistence: AsyncMock
    ) -> None:
        dispatch.register_agent("alpha")
        persistence.delete_agent_config.return_value = True
        await manage.remove_agent("alpha")
        assert "alpha" not in dispatch._known_agents

    @pytest.mark.asyncio
    async def test_remove_nonexistent_returns_false(
        self, manage: ManageAgents, persistence: AsyncMock
    ) -> None:
        persistence.delete_agent_config.return_value = False
        result = await manage.remove_agent("ghost")
        assert result is False


class TestListAndGet:
    @pytest.mark.asyncio
    async def test_list_delegates_to_persistence(
        self, manage: ManageAgents, persistence: AsyncMock
    ) -> None:
        configs = [AgentConfig.create(name="a"), AgentConfig.create(name="b")]
        persistence.list_agent_configs.return_value = configs
        result = await manage.list_agents()
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_get_delegates_to_persistence(
        self, manage: ManageAgents, persistence: AsyncMock
    ) -> None:
        config = AgentConfig.create(name="alpha")
        persistence.find_agent_config.return_value = config
        result = await manage.get_agent("alpha")
        assert result is not None
        assert result.name == "alpha"


class TestLoadAllFromDB:
    @pytest.mark.asyncio
    async def test_load_registers_all_agents(
        self, manage: ManageAgents, persistence: AsyncMock, supervisor: MagicMock
    ) -> None:
        configs = [
            AgentConfig.create(name="a", squad="s1"),
            AgentConfig.create(name="b", squad="s2"),
        ]
        persistence.list_agent_configs.return_value = configs
        with patch("fulcrum.use_cases.manage_agents.ClaudeCodeExecutor"):
            await manage.load_all_from_db()
        assert supervisor.register.call_count == 2
        assert len(manage._subscribe_tasks) == 2
