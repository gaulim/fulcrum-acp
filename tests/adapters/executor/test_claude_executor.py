"""Tests for ClaudeCodeExecutor — subprocess execution and result parsing."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from fulcrum.adapters.executor.claude_executor import (
    ClaudeCodeExecutor,
    ExecutorConfig,
)
from fulcrum.domain.command import Command
from fulcrum.domain.exceptions import ExecutionError, ExecutionTimeout


@pytest.fixture
def executor() -> ClaudeCodeExecutor:
    return ClaudeCodeExecutor(ExecutorConfig(timeout_sec=5))


@pytest.fixture
def command() -> Command:
    return Command.create("agent-1", "analyze project structure")


class TestClaudeCodeExecutor:
    @pytest.mark.asyncio
    async def test_successful_execution(
        self,
        executor: ClaudeCodeExecutor,
        command: Command,
    ) -> None:
        expected = json.dumps({"result": "analysis complete"})
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (expected.encode(), b"")
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await executor.execute(command)

        assert result == expected

    @pytest.mark.asyncio
    async def test_nonzero_exit_raises_execution_error(
        self,
        executor: ClaudeCodeExecutor,
        command: Command,
    ) -> None:
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"", b"fatal error")
        mock_proc.returncode = 1

        with (
            patch("asyncio.create_subprocess_exec", return_value=mock_proc),
            pytest.raises(ExecutionError, match="fatal error"),
        ):
            await executor.execute(command)

    @pytest.mark.asyncio
    async def test_timeout_raises_execution_timeout(
        self,
        executor: ClaudeCodeExecutor,
        command: Command,
    ) -> None:
        mock_proc = AsyncMock()
        mock_proc.communicate.side_effect = TimeoutError()
        mock_proc.kill = MagicMock()
        mock_proc.wait = AsyncMock()

        with (
            patch("asyncio.create_subprocess_exec", return_value=mock_proc),
            pytest.raises(ExecutionTimeout, match="timed out"),
        ):
            await executor.execute(command)

        mock_proc.kill.assert_called_once()

    @pytest.mark.asyncio
    async def test_passes_correct_cli_args(
        self,
        command: Command,
    ) -> None:
        config = ExecutorConfig(model="opus", worktree="/tmp/work")
        executor = ClaudeCodeExecutor(config)

        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b'{"ok": true}', b"")
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            await executor.execute(command)

        call_args = mock_exec.call_args
        args = call_args[0]
        assert "claude" in args
        assert "--model" in args
        assert "opus" in args
        assert "--print" in args
        assert "--output-format" in args
        assert "json" in args
        assert "-p" in args
        assert command.payload in args
        assert call_args[1]["cwd"] == "/tmp/work"


class TestParseResult:
    def test_valid_json(self) -> None:
        raw = '{"result": "ok", "cost": 0.01}'
        parsed = ClaudeCodeExecutor.parse_result(raw)
        assert parsed == {"result": "ok", "cost": 0.01}

    def test_invalid_json_raises(self) -> None:
        with pytest.raises(ExecutionError, match="invalid JSON"):
            ClaudeCodeExecutor.parse_result("not json {{{")
