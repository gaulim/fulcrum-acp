"""Tests for DispatchCommand use case."""

from unittest.mock import AsyncMock

import pytest

from fulcrum.domain.command import CommandStatus
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand


@pytest.fixture
def message_port() -> AsyncMock:
    return AsyncMock(spec=MessagePort)


@pytest.fixture
def persistence_port() -> AsyncMock:
    return AsyncMock(spec=PersistencePort)


@pytest.fixture
def dispatcher(message_port: AsyncMock, persistence_port: AsyncMock) -> DispatchCommand:
    return DispatchCommand(message_port, persistence_port)


class TestParseRouting:
    @pytest.mark.asyncio
    async def test_hash_prefix_routes_to_named_agent(
        self, dispatcher: DispatchCommand, message_port: AsyncMock
    ) -> None:
        cmd = await dispatcher.handle("#coder fix the bug")
        assert cmd.target_agent == "coder"
        assert cmd.payload == "fix the bug"

    @pytest.mark.asyncio
    async def test_bare_text_raises_value_error(self, dispatcher: DispatchCommand) -> None:
        with pytest.raises(ValueError, match="missing agent prefix"):
            await dispatcher.handle("analyze this project")

    @pytest.mark.asyncio
    async def test_hash_prefix_with_underscore_agent(self, dispatcher: DispatchCommand) -> None:
        cmd = await dispatcher.handle("#code_reviewer check style")
        assert cmd.target_agent == "code_reviewer"
        assert cmd.payload == "check style"

    @pytest.mark.asyncio
    async def test_whitespace_stripped(self, dispatcher: DispatchCommand) -> None:
        cmd = await dispatcher.handle("  #coder fix it  ")
        assert cmd.target_agent == "coder"
        assert cmd.payload == "fix it"


class TestDispatchLifecycle:
    @pytest.mark.asyncio
    async def test_command_transitions_to_dispatched(self, dispatcher: DispatchCommand) -> None:
        cmd = await dispatcher.handle("#coder do it")
        assert cmd.status == CommandStatus.DISPATCHED

    @pytest.mark.asyncio
    async def test_persists_command(
        self, dispatcher: DispatchCommand, persistence_port: AsyncMock
    ) -> None:
        await dispatcher.handle("#coder do it")
        persistence_port.save_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_publishes_to_agent_channel(
        self, dispatcher: DispatchCommand, message_port: AsyncMock
    ) -> None:
        await dispatcher.handle("#coder do it")
        call_args = message_port.publish.call_args
        assert call_args[0][0] == "agent:coder"

    @pytest.mark.asyncio
    async def test_empty_input_raises_value_error(self, dispatcher: DispatchCommand) -> None:
        with pytest.raises(ValueError, match="empty command"):
            await dispatcher.handle("")

    @pytest.mark.asyncio
    async def test_whitespace_only_raises_value_error(self, dispatcher: DispatchCommand) -> None:
        with pytest.raises(ValueError, match="empty command"):
            await dispatcher.handle("   ")

    @pytest.mark.asyncio
    async def test_multiline_payload_preserved(self, dispatcher: DispatchCommand) -> None:
        cmd = await dispatcher.handle("#coder line1\nline2\nline3")
        assert "line1\nline2\nline3" in cmd.payload


class TestUnknownAgentValidation:
    @pytest.mark.asyncio
    async def test_unknown_agent_raises_value_error(
        self, message_port: AsyncMock, persistence_port: AsyncMock
    ) -> None:
        dispatch = DispatchCommand(message_port, persistence_port, known_agents={"alpha", "beta"})
        with pytest.raises(ValueError, match="unknown agent: coder"):
            await dispatch.handle("#coder do it")

    @pytest.mark.asyncio
    async def test_known_agent_passes(
        self, message_port: AsyncMock, persistence_port: AsyncMock
    ) -> None:
        dispatch = DispatchCommand(message_port, persistence_port, known_agents={"coder"})
        cmd = await dispatch.handle("#coder do it")
        assert cmd.target_agent == "coder"

    @pytest.mark.asyncio
    async def test_no_known_agents_skips_validation(self, dispatcher: DispatchCommand) -> None:
        cmd = await dispatcher.handle("#anyone do it")
        assert cmd.target_agent == "anyone"


class TestDynamicRegistration:
    def test_register_agent_adds_to_known(
        self, message_port: AsyncMock, persistence_port: AsyncMock
    ) -> None:
        dispatch = DispatchCommand(message_port, persistence_port, known_agents=set())
        dispatch.register_agent("alpha")
        assert "alpha" in dispatch._known_agents

    def test_unregister_agent_removes_from_known(
        self, message_port: AsyncMock, persistence_port: AsyncMock
    ) -> None:
        dispatch = DispatchCommand(message_port, persistence_port, known_agents={"alpha"})
        dispatch.unregister_agent("alpha")
        assert "alpha" not in dispatch._known_agents

    def test_unregister_nonexistent_is_noop(
        self, message_port: AsyncMock, persistence_port: AsyncMock
    ) -> None:
        dispatch = DispatchCommand(message_port, persistence_port, known_agents=set())
        dispatch.unregister_agent("ghost")  # should not raise

    @pytest.mark.asyncio
    async def test_registered_agent_dispatches(
        self, message_port: AsyncMock, persistence_port: AsyncMock
    ) -> None:
        dispatch = DispatchCommand(message_port, persistence_port, known_agents=set())
        dispatch.register_agent("alpha")
        cmd = await dispatch.handle("#alpha do it")
        assert cmd.target_agent == "alpha"
