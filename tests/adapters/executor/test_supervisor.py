"""Tests for Supervisor — crash simulation, auto-restart, agent status."""

import pytest

from fulcrum.adapters.executor.supervisor import Supervisor, SupervisorConfig
from fulcrum.domain.command import Command
from fulcrum.domain.exceptions import ExecutionError, SupervisorError
from fulcrum.ports.executor_port import ExecutorPort


class FakeExecutor(ExecutorPort):
    """Executor that succeeds on execute."""

    async def execute(self, command: Command) -> str:
        return '{"result": "ok"}'


class FailingExecutor(ExecutorPort):
    """Executor that always fails."""

    async def execute(self, command: Command) -> str:
        raise ExecutionError("process crashed")


class FailThenSucceedExecutor(ExecutorPort):
    """Executor that fails N times, then succeeds."""

    def __init__(self, fail_count: int) -> None:
        self._fail_count = fail_count
        self._attempts = 0

    async def execute(self, command: Command) -> str:
        self._attempts += 1
        if self._attempts <= self._fail_count:
            raise ExecutionError(f"crash #{self._attempts}")
        return '{"result": "recovered"}'


@pytest.fixture
def command() -> Command:
    return Command.create("alpha", "test task")


class TestSupervisorRegistration:
    def test_register_agent(self) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        agents = sup.list_agents()
        assert len(agents) == 1
        assert agents[0].name == "alpha"
        assert agents[0].squad == "squad-1"
        assert agents[0].status == "IDLE"

    def test_duplicate_register_raises(self) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        with pytest.raises(SupervisorError, match="already registered"):
            sup.register("alpha", "squad-1", FakeExecutor())

    def test_list_multiple_agents(self) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        sup.register("beta", "squad-2", FakeExecutor())
        assert len(sup.list_agents()) == 2


class TestSupervisorUnregister:
    def test_unregister_removes_agent(self) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        sup.unregister("alpha")
        assert len(sup.list_agents()) == 0

    def test_unregister_unknown_raises(self) -> None:
        sup = Supervisor()
        with pytest.raises(SupervisorError, match="not registered"):
            sup.unregister("ghost")

    @pytest.mark.asyncio
    async def test_unregister_while_executing_raises(self, command: Command) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        # Simulate executing state
        sup._agents["alpha"].current_command_id = "cmd-123"
        with pytest.raises(SupervisorError, match="currently executing"):
            sup.unregister("alpha")

    def test_unregister_then_reregister(self) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        sup.unregister("alpha")
        sup.register("alpha", "squad-2", FakeExecutor())
        agents = sup.list_agents()
        assert len(agents) == 1
        assert agents[0].squad == "squad-2"


class TestSupervisorExecution:
    @pytest.mark.asyncio
    async def test_successful_execution(self, command: Command) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        result = await sup.execute(command)
        assert result == '{"result": "ok"}'

    @pytest.mark.asyncio
    async def test_status_idle_after_execution(self, command: Command) -> None:
        sup = Supervisor()
        sup.register("alpha", "squad-1", FakeExecutor())
        await sup.execute(command)
        status = sup.get_status("alpha")
        assert status.status == "IDLE"
        assert status.current_command_id is None
        assert status.total_commands_processed == 1

    @pytest.mark.asyncio
    async def test_unknown_agent_raises_supervisor_error(self) -> None:
        sup = Supervisor()
        cmd = Command.create("unknown", "test task")
        with pytest.raises(SupervisorError, match="not registered"):
            await sup.execute(cmd)

    def test_supervisor_is_executor_port(self) -> None:
        assert isinstance(Supervisor(), ExecutorPort)


class TestSupervisorCrashRecovery:
    @pytest.mark.asyncio
    async def test_auto_restart_on_crash(self, command: Command) -> None:
        sup = Supervisor(SupervisorConfig(max_restarts=3, restart_delay_sec=0))
        sup.register("alpha", "squad-1", FailThenSucceedExecutor(fail_count=2))
        result = await sup.execute(command)
        assert result == '{"result": "recovered"}'

    @pytest.mark.asyncio
    async def test_max_restarts_exceeded(self, command: Command) -> None:
        sup = Supervisor(SupervisorConfig(max_restarts=2, restart_delay_sec=0))
        sup.register("alpha", "squad-1", FailingExecutor())
        with pytest.raises(SupervisorError, match="exceeded max restarts"):
            await sup.execute(command)

    @pytest.mark.asyncio
    async def test_failure_tracking(self, command: Command) -> None:
        sup = Supervisor(SupervisorConfig(max_restarts=1, restart_delay_sec=0))
        sup.register("alpha", "squad-1", FailingExecutor())
        with pytest.raises(SupervisorError):
            await sup.execute(command)
        status = sup.get_status("alpha")
        assert status.total_failures == 2  # initial + 1 restart
        assert status.status == "IDLE"  # consecutive_failures < max_restarts default(3)

    @pytest.mark.asyncio
    async def test_unreachable_after_many_failures(self, command: Command) -> None:
        sup = Supervisor(SupervisorConfig(max_restarts=3, restart_delay_sec=0))
        sup.register("alpha", "squad-1", FailingExecutor())
        with pytest.raises(SupervisorError):
            await sup.execute(command)
        status = sup.get_status("alpha")
        # 4 failures (initial + 3 restarts) >= max_restarts default(3)
        assert status.total_failures == 4
        assert status.status == "UNREACHABLE"

    @pytest.mark.asyncio
    async def test_crash_events_recorded(self, command: Command) -> None:
        sup = Supervisor(SupervisorConfig(max_restarts=1, restart_delay_sec=0))
        sup.register("alpha", "squad-1", FailingExecutor())
        with pytest.raises(SupervisorError):
            await sup.execute(command)
        # Access internal agent for event verification
        agent = sup._agents["alpha"]
        assert len(agent.events) == 2
        assert agent.events[0].agent_name == "alpha"
        error_lower = agent.events[0].error.lower()
        assert "crash" in error_lower or "process" in error_lower
