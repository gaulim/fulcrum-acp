"""Tests for domain events — immutability and construction."""

import pytest

from fulcrum.domain.events import AgentCrashed, CommandCompleted, CommandDispatched


class TestDomainEvents:
    def test_command_dispatched_is_frozen(self) -> None:
        event = CommandDispatched(command_id="abc", target_agent="agent-1", trace_id="t1")
        with pytest.raises(AttributeError):
            event.command_id = "xyz"

    def test_agent_crashed_fields(self) -> None:
        event = AgentCrashed(agent_name="agent-1", error="OOM")
        assert event.agent_name == "agent-1"
        assert event.error == "OOM"

    def test_command_completed_fields(self) -> None:
        event = CommandCompleted(command_id="abc", result="done")
        assert event.command_id == "abc"
        assert event.result == "done"
