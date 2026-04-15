"""Health-check and heartbeat monitoring for supervised agents."""

import asyncio
import logging
from datetime import UTC, datetime

from fulcrum.domain.agent import AgentStatus
from fulcrum.ports.persistence_port import PersistencePort

logger = logging.getLogger(__name__)

_DEFAULT_HEARTBEAT_INTERVAL = 15
_DEFAULT_STALE_THRESHOLD = 60


class ObserveAgents:
    """Monitor agent health via heartbeat timestamps in persistence.

    Periodically scans agent statuses and flags agents whose last_heartbeat
    exceeds the stale threshold as UNREACHABLE.
    """

    def __init__(
        self,
        persistence: PersistencePort,
        *,
        heartbeat_interval_sec: int = _DEFAULT_HEARTBEAT_INTERVAL,
        stale_threshold_sec: int = _DEFAULT_STALE_THRESHOLD,
    ) -> None:
        self._persistence = persistence
        self._heartbeat_interval = heartbeat_interval_sec
        self._stale_threshold = stale_threshold_sec
        self._agent_names: list[str] = []
        self._running = False

    def register(self, agent_name: str) -> None:
        """Register an agent name for health monitoring.

        Args:
            agent_name: The name of the agent to monitor.
        """
        if agent_name not in self._agent_names:
            self._agent_names.append(agent_name)

    def unregister(self, agent_name: str) -> None:
        """Remove an agent from health monitoring.

        Args:
            agent_name: The name of the agent to stop monitoring.
        """
        if agent_name in self._agent_names:
            self._agent_names.remove(agent_name)

    async def check_health(self) -> list[AgentStatus]:
        """Run a single health-check pass across all registered agents.

        Returns:
            List of agent statuses with stale agents marked UNREACHABLE.
        """
        results: list[AgentStatus] = []
        now = datetime.now(UTC)

        for name in self._agent_names:
            status = await self._persistence.find_agent_status(name)
            if status is None:
                continue

            if status.last_heartbeat:
                last_hb = datetime.fromisoformat(status.last_heartbeat)
                age_sec = (now - last_hb).total_seconds()
                if age_sec > self._stale_threshold and status.status != "UNREACHABLE":
                    status.status = "UNREACHABLE"
                    await self._persistence.save_agent_status(status)
                    logger.warning(
                        "agent=%s stale heartbeat age=%.0fs",
                        name,
                        age_sec,
                    )

            results.append(status)

        return results

    async def run_loop(self) -> None:
        """Run continuous health-check loop.

        Call this as a background task. Stops when _running is set to False.
        """
        self._running = True
        logger.info(
            "observe loop started interval=%ds agents=%s",
            self._heartbeat_interval,
            self._agent_names,
        )
        while self._running:
            await self.check_health()
            await asyncio.sleep(self._heartbeat_interval)

    def stop(self) -> None:
        """Signal the run_loop to stop."""
        self._running = False
