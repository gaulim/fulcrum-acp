"""Agent orchestration — receive command, persist, delegate, report."""

import logging

from fulcrum.domain.command import Command, CommandStatus
from fulcrum.domain.exceptions import ExecutionError, ExecutionTimeout, SupervisorError
from fulcrum.ports.executor_port import ExecutorPort
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort

logger = logging.getLogger(__name__)


class OrchestrateAgent:
    """Coordinate command lifecycle: receive, persist, execute, report.

    This use case handles the core agent loop:
    1. Save command locally (crash-safe)
    2. Transition to RUNNING
    3. Delegate to executor
    4. Report result or failure
    """

    def __init__(
        self,
        message_port: MessagePort,
        executor_port: ExecutorPort,
        persistence_port: PersistencePort,
    ) -> None:
        self._messages = message_port
        self._executor = executor_port
        self._persistence = persistence_port

    async def handle_command(self, command: Command) -> None:
        """Process a single command through its full lifecycle.

        Args:
            command: The command to execute.
        """
        logger.info(
            "handling command=%s agent=%s trace=%s",
            command.id,
            command.target_agent,
            command.trace_id,
        )

        # Persist before execution for crash recovery
        await self._persistence.save_command(command)

        command.transition_to(CommandStatus.RUNNING)
        await self._messages.update_status(command.id, CommandStatus.RUNNING)

        try:
            result = await self._executor.execute(command)
            await self._complete(command, result)
        except (ExecutionError, ExecutionTimeout, SupervisorError) as exc:
            await self._fail(command, str(exc))

    async def _complete(self, command: Command, result: str) -> None:
        """Mark command as done and persist result."""
        command.result = result
        command.transition_to(CommandStatus.DONE)
        await self._persistence.save_command(command)
        await self._messages.update_status(
            command.id,
            CommandStatus.DONE,
            result=result,
        )
        logger.info(
            "command completed command=%s trace=%s",
            command.id,
            command.trace_id,
        )

    async def _fail(self, command: Command, error: str) -> None:
        """Mark command as failed and persist error."""
        command.error = error
        command.transition_to(CommandStatus.FAILED)
        await self._persistence.save_command(command)
        await self._messages.update_status(
            command.id,
            CommandStatus.FAILED,
            error=error,
        )
        logger.warning(
            "command failed command=%s trace=%s error=%s",
            command.id,
            command.trace_id,
            error,
        )
