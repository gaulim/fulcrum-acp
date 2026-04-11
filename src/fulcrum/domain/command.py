"""Command entity with state transition rules."""

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import Enum


class CommandStatus(Enum):
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


VALID_TRANSITIONS: dict[CommandStatus, set[CommandStatus]] = {
    CommandStatus.PENDING: {CommandStatus.DISPATCHED},
    CommandStatus.DISPATCHED: {CommandStatus.RUNNING, CommandStatus.PENDING},
    CommandStatus.RUNNING: {CommandStatus.DONE, CommandStatus.FAILED},
    CommandStatus.FAILED: {CommandStatus.PENDING},
    CommandStatus.DONE: set(),
}


class InvalidTransition(Exception):
    """Raised when an invalid state transition is attempted."""


@dataclass
class Command:
    """Command entity representing a unit of work for an agent."""

    id: str
    target_agent: str
    payload: str
    status: CommandStatus
    created_at: str
    trace_id: str
    result: str | None = None
    error: str | None = None
    retry_count: int = 0
    max_retries: int = 3

    @staticmethod
    def create(target: str, payload: str) -> Command:
        """Create a new Command in PENDING status."""
        now = datetime.now(UTC).isoformat()
        return Command(
            id=uuid.uuid4().hex,
            target_agent=target,
            payload=payload,
            status=CommandStatus.PENDING,
            created_at=now,
            trace_id=uuid.uuid4().hex[:16],
        )

    def can_retry(self) -> bool:
        """Check if this command can be retried."""
        return self.status == CommandStatus.FAILED and self.retry_count < self.max_retries

    def transition_to(self, new_status: CommandStatus) -> None:
        """Transition to a new status, raising InvalidTransition if not allowed."""
        if new_status not in VALID_TRANSITIONS.get(self.status, set()):
            raise InvalidTransition(f"{self.status.value} → {new_status.value}")
        self.status = new_status

    def to_json(self) -> str:
        """Serialize to JSON string."""
        d = asdict(self)
        d["status"] = self.status.value
        return json.dumps(d)

    @staticmethod
    def from_json(data: str) -> Command:
        """Deserialize from JSON string."""
        d = json.loads(data)
        d["status"] = CommandStatus(d["status"])
        return Command(**d)
