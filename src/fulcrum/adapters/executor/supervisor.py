"""Process supervisor — monitors executor health and auto-restarts on crash."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

from fulcrum.domain.agent import AgentStatus
from fulcrum.domain.command import Command
from fulcrum.domain.events import AgentCrashed
from fulcrum.domain.exceptions import ExecutionError, SupervisorError
from fulcrum.ports.executor_port import ExecutorPort

logger = logging.getLogger(__name__)

_DEFAULT_MAX_RESTARTS = 3
_DEFAULT_RESTART_DELAY_SEC = 2.0


@dataclass
class SupervisorConfig:
    """Configuration for the Supervisor."""

    max_restarts: int = _DEFAULT_MAX_RESTARTS
    restart_delay_sec: float = _DEFAULT_RESTART_DELAY_SEC


@dataclass
class SupervisedAgent:
    """Tracks an agent's runtime state within the supervisor."""

    name: str
    squad: str
    executor: ExecutorPort
    consecutive_failures: int = 0
    total_commands: int = 0
    total_failures: int = 0
    current_command_id: str | None = None
    last_heartbeat: str = ""
    events: list = field(default_factory=list)

    def to_status(self) -> AgentStatus:
        """Build an AgentStatus snapshot."""
        status = "RUNNING" if self.current_command_id else "IDLE"
        if self.consecutive_failures >= _DEFAULT_MAX_RESTARTS:
            status = "UNREACHABLE"
        return AgentStatus(
            name=self.name,
            squad=self.squad,
            status=status,
            last_heartbeat=self.last_heartbeat,
            current_command_id=self.current_command_id,
            iteration_count=self.total_commands,
            total_commands_processed=self.total_commands,
            total_failures=self.total_failures,
        )


class Supervisor(ExecutorPort):
    """Supervise agent execution with auto-restart on failure."""

    def __init__(self, config: SupervisorConfig | None = None) -> None:
        self._config = config or SupervisorConfig()
        self._agents: dict[str, SupervisedAgent] = {}

    def register(self, name: str, squad: str, executor: ExecutorPort) -> None:
        """Register an agent under supervision.

        Args:
            name: Unique agent identifier.
            squad: Squad the agent belongs to.
            executor: The executor port instance for this agent.

        Raises:
            SupervisorError: If agent name is already registered.
        """
        if name in self._agents:
            raise SupervisorError(f"agent already registered: {name}")
        self._agents[name] = SupervisedAgent(
            name=name,
            squad=squad,
            executor=executor,
            last_heartbeat=datetime.now(UTC).isoformat(),
        )
        logger.info("registered agent=%s squad=%s", name, squad)

    def unregister(self, name: str) -> None:
        """Remove an agent from supervision.

        Args:
            name: Agent identifier to remove.

        Raises:
            SupervisorError: If agent is not registered or currently executing.
        """
        if name not in self._agents:
            raise SupervisorError(f"agent not registered: {name}")
        agent = self._agents[name]
        if agent.current_command_id is not None:
            raise SupervisorError(f"agent {name} is currently executing")
        del self._agents[name]
        logger.info("unregistered agent=%s", name)

    def get_status(self, name: str) -> AgentStatus:
        """Get the current status of a supervised agent.

        Raises:
            KeyError: If the agent is not registered.
        """
        return self._agents[name].to_status()

    def list_agents(self) -> list[AgentStatus]:
        """Return status of all supervised agents."""
        return [agent.to_status() for agent in self._agents.values()]

    async def execute(self, command: Command) -> str:
        """Execute a command through a supervised agent with auto-retry.

        Routes to the agent identified by ``command.target_agent``.

        Returns:
            Execution result string.

        Raises:
            SupervisorError: If the agent is not registered or max restarts exceeded.
        """
        name = command.target_agent
        if name not in self._agents:
            raise SupervisorError(f"agent not registered: {name}")
        agent = self._agents[name]
        agent.current_command_id = command.id
        agent.last_heartbeat = datetime.now(UTC).isoformat()

        try:
            result = await self._execute_with_retry(agent, command)
            agent.consecutive_failures = 0
            agent.total_commands += 1
            return result
        finally:
            agent.current_command_id = None
            agent.last_heartbeat = datetime.now(UTC).isoformat()

    async def _execute_with_retry(
        self,
        agent: SupervisedAgent,
        command: Command,
    ) -> str:
        """Attempt execution with automatic retries on failure."""
        last_error: Exception | None = None

        for attempt in range(self._config.max_restarts + 1):
            try:
                return await agent.executor.execute(command)
            except ExecutionError as exc:
                agent.consecutive_failures += 1
                agent.total_failures += 1
                last_error = exc

                event = AgentCrashed(agent_name=agent.name, error=str(exc))
                agent.events.append(event)
                logger.warning(
                    "agent=%s crashed attempt=%d/%d error=%s",
                    agent.name,
                    attempt + 1,
                    self._config.max_restarts + 1,
                    exc,
                )

                if attempt < self._config.max_restarts:
                    await asyncio.sleep(self._config.restart_delay_sec)

        raise SupervisorError(
            f"agent {agent.name} exceeded max restarts ({self._config.max_restarts})"
        ) from last_error

    async def reset_session(self, agent_name: str) -> None:
        """Delegate session reset to the agent's executor."""
        if agent_name not in self._agents:
            return
        await self._agents[agent_name].executor.reset_session(agent_name)
