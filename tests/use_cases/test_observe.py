"""Tests for ObserveAgents use case."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from fulcrum.domain.agent import AgentStatus
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.observe import ObserveAgents


def _make_status(
    name: str = "bot-1",
    status: str = "IDLE",
    heartbeat_age_sec: int = 0,
) -> AgentStatus:
    hb = datetime.now(UTC) - timedelta(seconds=heartbeat_age_sec)
    return AgentStatus(
        name=name,
        squad="default",
        status=status,
        last_heartbeat=hb.isoformat(),
        current_command_id=None,
        iteration_count=0,
        total_commands_processed=0,
        total_failures=0,
    )


@pytest.fixture
def persistence() -> AsyncMock:
    return AsyncMock(spec=PersistencePort)


@pytest.fixture
def observer(persistence: AsyncMock) -> ObserveAgents:
    obs = ObserveAgents(persistence, stale_threshold_sec=30)
    obs.register("bot-1")
    obs.register("bot-2")
    return obs


class TestRegister:
    def test_register_adds_agent(self, persistence: AsyncMock) -> None:
        obs = ObserveAgents(persistence)
        obs.register("agent-a")
        assert "agent-a" in obs._agent_names

    def test_register_deduplicates(self, persistence: AsyncMock) -> None:
        obs = ObserveAgents(persistence)
        obs.register("agent-a")
        obs.register("agent-a")
        assert obs._agent_names.count("agent-a") == 1


class TestCheckHealth:
    @pytest.mark.asyncio
    async def test_healthy_agent_stays_idle(
        self, observer: ObserveAgents, persistence: AsyncMock
    ) -> None:
        persistence.find_agent_status.return_value = _make_status(heartbeat_age_sec=5)
        results = await observer.check_health()
        assert len(results) >= 1
        assert results[0].status == "IDLE"
        persistence.save_agent_status.assert_not_called()

    @pytest.mark.asyncio
    async def test_stale_agent_marked_unreachable(
        self, observer: ObserveAgents, persistence: AsyncMock
    ) -> None:
        persistence.find_agent_status.return_value = _make_status(heartbeat_age_sec=60)
        results = await observer.check_health()
        assert results[0].status == "UNREACHABLE"
        persistence.save_agent_status.assert_called()

    @pytest.mark.asyncio
    async def test_already_unreachable_not_saved_again(
        self, observer: ObserveAgents, persistence: AsyncMock
    ) -> None:
        persistence.find_agent_status.return_value = _make_status(
            heartbeat_age_sec=120, status="UNREACHABLE"
        )
        await observer.check_health()
        persistence.save_agent_status.assert_not_called()

    @pytest.mark.asyncio
    async def test_unknown_agent_skipped(
        self, observer: ObserveAgents, persistence: AsyncMock
    ) -> None:
        persistence.find_agent_status.return_value = None
        results = await observer.check_health()
        assert results == []


class TestUnregister:
    def test_unregister_removes_agent(self, persistence: AsyncMock) -> None:
        obs = ObserveAgents(persistence)
        obs.register("agent-a")
        obs.unregister("agent-a")
        assert "agent-a" not in obs._agent_names

    def test_unregister_nonexistent_is_noop(self, persistence: AsyncMock) -> None:
        obs = ObserveAgents(persistence)
        obs.unregister("ghost")  # should not raise
        assert "ghost" not in obs._agent_names


class TestStop:
    def test_stop_sets_running_false(self, observer: ObserveAgents) -> None:
        observer._running = True
        observer.stop()
        assert observer._running is False
