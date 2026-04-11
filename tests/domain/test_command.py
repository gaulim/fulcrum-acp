"""Tests for Command entity — pure domain logic, zero external dependencies."""

import pytest

from fulcrum.domain.command import VALID_TRANSITIONS, Command, CommandStatus, InvalidTransition


class TestCommandCreate:
    def test_create_sets_pending_status(self) -> None:
        cmd = Command.create("agent-1", "analyze project")
        assert cmd.status == CommandStatus.PENDING
        assert cmd.target_agent == "agent-1"
        assert cmd.payload == "analyze project"
        assert cmd.retry_count == 0
        assert cmd.max_retries == 3

    def test_create_generates_unique_ids(self) -> None:
        cmd1 = Command.create("agent-1", "task 1")
        cmd2 = Command.create("agent-1", "task 2")
        assert cmd1.id != cmd2.id
        assert cmd1.trace_id != cmd2.trace_id

    def test_create_sets_iso_timestamp(self) -> None:
        cmd = Command.create("agent-1", "task")
        # ISO 8601 format with timezone
        assert "T" in cmd.created_at
        assert cmd.created_at.endswith("+00:00")


class TestCommandTransitions:
    def test_pending_to_dispatched(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        assert cmd.status == CommandStatus.DISPATCHED

    def test_dispatched_to_running(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        cmd.transition_to(CommandStatus.RUNNING)
        assert cmd.status == CommandStatus.RUNNING

    def test_running_to_done(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        cmd.transition_to(CommandStatus.RUNNING)
        cmd.transition_to(CommandStatus.DONE)
        assert cmd.status == CommandStatus.DONE

    def test_running_to_failed(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        cmd.transition_to(CommandStatus.RUNNING)
        cmd.transition_to(CommandStatus.FAILED)
        assert cmd.status == CommandStatus.FAILED

    def test_failed_to_pending_retry(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        cmd.transition_to(CommandStatus.RUNNING)
        cmd.transition_to(CommandStatus.FAILED)
        cmd.transition_to(CommandStatus.PENDING)
        assert cmd.status == CommandStatus.PENDING

    def test_dispatched_timeout_to_pending(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        cmd.transition_to(CommandStatus.PENDING)
        assert cmd.status == CommandStatus.PENDING

    def test_invalid_transition_raises(self) -> None:
        cmd = Command.create("agent-1", "task")
        with pytest.raises(InvalidTransition):
            cmd.transition_to(CommandStatus.RUNNING)

    def test_done_is_terminal(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.transition_to(CommandStatus.DISPATCHED)
        cmd.transition_to(CommandStatus.RUNNING)
        cmd.transition_to(CommandStatus.DONE)
        with pytest.raises(InvalidTransition):
            cmd.transition_to(CommandStatus.PENDING)

    def test_all_transitions_covered(self) -> None:
        """Verify VALID_TRANSITIONS covers all statuses."""
        for status in CommandStatus:
            assert status in VALID_TRANSITIONS


class TestCommandRetry:
    def test_can_retry_when_failed_under_max(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.status = CommandStatus.FAILED
        cmd.retry_count = 2
        assert cmd.can_retry() is True

    def test_cannot_retry_at_max(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.status = CommandStatus.FAILED
        cmd.retry_count = 3
        assert cmd.can_retry() is False

    def test_cannot_retry_when_not_failed(self) -> None:
        cmd = Command.create("agent-1", "task")
        assert cmd.can_retry() is False


class TestCommandSerialization:
    def test_json_roundtrip(self) -> None:
        original = Command.create("agent-1", "analyze project")
        json_str = original.to_json()
        restored = Command.from_json(json_str)
        assert restored.id == original.id
        assert restored.target_agent == original.target_agent
        assert restored.payload == original.payload
        assert restored.status == original.status
        assert restored.created_at == original.created_at
        assert restored.trace_id == original.trace_id

    def test_json_preserves_result_and_error(self) -> None:
        cmd = Command.create("agent-1", "task")
        cmd.result = "success output"
        cmd.error = None
        restored = Command.from_json(cmd.to_json())
        assert restored.result == "success output"
        assert restored.error is None
