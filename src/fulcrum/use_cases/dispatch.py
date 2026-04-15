"""Command dispatch — parse user input and route to the correct agent."""

import logging
import re

from fulcrum.domain.command import Command, CommandStatus
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort

logger = logging.getLogger(__name__)

# Pattern: #agent_name followed by the command payload
_AGENT_RE = re.compile(r"^#([\w-]+)\s+(.+)", re.DOTALL)


class DispatchCommand:
    """Parse user input, create a Command, and route it to the target agent.

    Routing rules (deterministic):
    - ``#agent_name payload`` -> route to *agent_name*
    - bare text -> raise ValueError (agent prefix required)
    """

    def __init__(
        self,
        message_port: MessagePort,
        persistence_port: PersistencePort,
        known_agents: set[str] | None = None,
    ) -> None:
        self._messages = message_port
        self._persistence = persistence_port
        self._known_agents = known_agents or set()

    def register_agent(self, name: str) -> None:
        """Add an agent to the known agents set."""
        self._known_agents.add(name)

    def unregister_agent(self, name: str) -> None:
        """Remove an agent from the known agents set."""
        self._known_agents.discard(name)

    async def handle(self, raw_input: str) -> Command:
        """Parse raw user input into a Command and dispatch it.

        Args:
            raw_input: The raw text from the user interface.

        Returns:
            The created Command (in DISPATCHED status).

        Raises:
            ValueError: If raw_input is empty or whitespace-only.
        """
        text = raw_input.strip()
        if not text:
            raise ValueError("empty command")

        target, payload = self._parse(text)

        if self._known_agents and target not in self._known_agents:
            raise ValueError(
                f"unknown agent: {target} (available: {', '.join(sorted(self._known_agents))})"
            )

        command = Command.create(target=target, payload=payload)

        logger.info(
            "dispatching command=%s agent=%s trace=%s",
            command.id,
            target,
            command.trace_id,
        )

        await self._persistence.save_command(command)
        await self._messages.publish(f"agent:{target}", command)

        command.transition_to(CommandStatus.DISPATCHED)

        return command

    @staticmethod
    def _parse(text: str) -> tuple[str, str]:
        """Extract target agent and payload from user text.

        Returns:
            (target_agent, payload) tuple.
        """
        match = _AGENT_RE.match(text)
        if match:
            return match.group(1), match.group(2).strip()
        raise ValueError("missing agent prefix: use #agent_name command")
