"""Dynamic agent lifecycle management — add, remove, list at runtime."""

import asyncio
import contextlib
import logging

from fulcrum.adapters.executor.claude_executor import ClaudeCodeExecutor, ExecutorConfig
from fulcrum.adapters.executor.supervisor import Supervisor
from fulcrum.adapters.workspace.file_workspace import FileWorkspace
from fulcrum.domain.agent import AgentConfig
from fulcrum.domain.command import Command, CommandStatus
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.observe import ObserveAgents
from fulcrum.use_cases.orchestrate import OrchestrateAgent

logger = logging.getLogger(__name__)


class ManageAgents:
    """Orchestrate agent CRUD with hot registration across all subsystems."""

    def __init__(
        self,
        persistence: PersistencePort,
        supervisor: Supervisor,
        observer: ObserveAgents,
        message_port: MessagePort,
        dispatch: DispatchCommand,
        orchestrate: OrchestrateAgent,
    ) -> None:
        self._persistence = persistence
        self._supervisor = supervisor
        self._observer = observer
        self._message_port = message_port
        self._dispatch = dispatch
        self._orchestrate = orchestrate
        self._subscribe_tasks: dict[str, asyncio.Task] = {}
        self._workspace_ports: dict[str, FileWorkspace] = {}

    async def add_agent(self, config: AgentConfig) -> None:
        """Persist config and hot-register agent across all subsystems."""
        await self._persistence.save_agent_config(config)

        executor = ClaudeCodeExecutor(ExecutorConfig(model=config.model, worktree=config.worktree))
        self._supervisor.register(config.name, config.squad, executor)
        self._observer.register(config.name)
        self._dispatch.register_agent(config.name)

        if config.ralph_loop_enabled:
            self._workspace_ports[config.name] = FileWorkspace(
                agent_name=config.name,
                storage=config.ralph_loop_storage,
                worktree=config.worktree,
            )

        task = asyncio.create_task(
            self._message_port.subscribe(f"agent:{config.name}", self._make_on_command()),
            name=f"subscribe:{config.name}",
        )
        self._subscribe_tasks[config.name] = task

        logger.info("agent added: %s (squad=%s)", config.name, config.squad)

    async def remove_agent(self, name: str) -> bool:
        """Unregister agent from all subsystems and delete from DB."""
        task = self._subscribe_tasks.pop(name, None)
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

        try:
            self._supervisor.unregister(name)
        except Exception:
            logger.debug("supervisor unregister skipped for %s", name)

        self._observer.unregister(name)
        self._dispatch.unregister_agent(name)
        self._workspace_ports.pop(name, None)

        deleted = await self._persistence.delete_agent_config(name)
        if deleted:
            logger.info("agent removed: %s", name)
        return deleted

    async def list_agents(self) -> list[AgentConfig]:
        """List all persisted agent configurations."""
        return await self._persistence.list_agent_configs()

    async def get_agent(self, name: str) -> AgentConfig | None:
        """Get a single agent configuration."""
        return await self._persistence.find_agent_config(name)

    async def load_all_from_db(self) -> None:
        """Hydrate all subsystems from persisted agent configs at startup."""
        configs = await self._persistence.list_agent_configs()
        for config in configs:
            executor = ClaudeCodeExecutor(
                ExecutorConfig(model=config.model, worktree=config.worktree)
            )
            self._supervisor.register(config.name, config.squad, executor)
            self._observer.register(config.name)
            self._dispatch.register_agent(config.name)

            if config.ralph_loop_enabled:
                self._workspace_ports[config.name] = FileWorkspace(
                    agent_name=config.name,
                    storage=config.ralph_loop_storage,
                    worktree=config.worktree,
                )

            task = asyncio.create_task(
                self._message_port.subscribe(f"agent:{config.name}", self._make_on_command()),
                name=f"subscribe:{config.name}",
            )
            self._subscribe_tasks[config.name] = task

        logger.info("loaded %d agents from DB", len(configs))

    def _make_on_command(self):
        """Create a subscribe callback for agent command processing."""
        orchestrate = self._orchestrate
        persistence = self._persistence

        async def _on_command(command: Command) -> None:
            result = await orchestrate.run(command)
            command.result = result
            command.transition_to(CommandStatus.COMPLETED)
            await persistence.save_command(command)

        return _on_command
