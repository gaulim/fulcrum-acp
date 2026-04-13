"""Ralph Loop session reset and checkpoint recovery."""

import logging

from fulcrum.ports.executor_port import ExecutorPort
from fulcrum.ports.workspace_port import WorkspacePort

logger = logging.getLogger(__name__)


class RecoverAgent:
    """Manage Ralph Loop lifecycle: checkpoint when threshold reached, restore on restart.

    The Ralph Loop prevents Claude Code context window degradation by tracking
    iteration counts and forcing session resets at configurable thresholds.
    """

    def __init__(
        self,
        workspace: WorkspacePort,
        executor: ExecutorPort | None = None,
    ) -> None:
        self._workspace = workspace
        self._executor = executor

    async def checkpoint_if_needed(self, agent_config: dict) -> bool:
        """Check iteration count and create checkpoint if threshold reached.

        Args:
            agent_config: Agent configuration dict containing ralph_loop settings.

        Returns:
            True if a checkpoint was created and session reset is needed.
        """
        ralph_cfg = agent_config.get("ralph_loop", {})
        if not ralph_cfg.get("enabled", False):
            return False

        threshold = ralph_cfg.get("reset_after_iterations", 10)

        iteration = await self._workspace.get_iteration_count()
        iteration += 1
        await self._workspace.set_iteration_count(iteration)

        if iteration >= threshold:
            progress = await self._workspace.load_progress()
            tasks = await self._workspace.load_tasks()
            await self._workspace.save_checkpoint(
                iteration,
                {
                    "progress": progress,
                    "tasks": tasks,
                },
            )
            await self._workspace.set_iteration_count(0)

            # Intentional session reset — clear Claude Code conversation context
            agent_name = agent_config.get("name", "")
            if self._executor and agent_name:
                await self._executor.reset_session(agent_name)
                logger.info("session reset for agent=%s", agent_name)

            logger.info(
                "ralph loop reset iteration=%d threshold=%d",
                iteration,
                threshold,
            )
            return True

        return False

    async def restore_from_checkpoint(self) -> dict | None:
        """Load the most recent checkpoint for resumption.

        Returns:
            Checkpoint data dict, or None if no checkpoint exists.
        """
        checkpoint = await self._workspace.load_latest_checkpoint()
        if checkpoint is not None:
            logger.info("restored from checkpoint")
        return checkpoint
