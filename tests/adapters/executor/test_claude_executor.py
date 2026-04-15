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
        raw = json.dumps({"result": "analysis complete"})
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (raw.encode(), b"")
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await executor.execute(command)

        assert result == "analysis complete"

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
        config = ExecutorConfig(model="opus", worktree="/tmp")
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
        assert call_args[1]["cwd"] == "/tmp"


class TestResumeSession:
    @pytest.mark.asyncio
    async def test_resume_adds_flags_when_session_exists(self, command: Command) -> None:
        config = ExecutorConfig(worktree="/tmp")
        executor = ClaudeCodeExecutor(config)
        executor.set_session_id("agent-1", "sess-abc123")

        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (
            json.dumps({"result": "ok", "session_id": "sess-abc123"}).encode(),
            b"",
        )
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            await executor.execute(command)

        args = mock_exec.call_args[0]
        assert "--resume" in args
        assert "sess-abc123" in args

    @pytest.mark.asyncio
    async def test_no_resume_without_session(self, command: Command) -> None:
        config = ExecutorConfig(worktree="/tmp")
        executor = ClaudeCodeExecutor(config)

        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b'{"result": "ok"}', b"")
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            await executor.execute(command)

        args = mock_exec.call_args[0]
        assert "--resume" not in args

    @pytest.mark.asyncio
    async def test_resume_failure_retries_fresh(self, command: Command) -> None:
        config = ExecutorConfig(worktree="/tmp")
        executor = ClaudeCodeExecutor(config)
        executor.set_session_id("agent-1", "sess-stale")

        fail_proc = AsyncMock()
        fail_proc.communicate.return_value = (b"", b"session not found")
        fail_proc.returncode = 1

        ok_proc = AsyncMock()
        ok_proc.communicate.return_value = (
            json.dumps({"result": "fresh", "session_id": "sess-new"}).encode(),
            b"",
        )
        ok_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", side_effect=[fail_proc, ok_proc]) as mock_exec:
            result = await executor.execute(command)

        assert result == "fresh"
        assert executor.get_session_id("agent-1") == "sess-new"
        # First call with --resume, second without
        first_args = mock_exec.call_args_list[0][0]
        second_args = mock_exec.call_args_list[1][0]
        assert "--resume" in first_args
        assert "sess-stale" in first_args
        assert "--resume" not in second_args

    @pytest.mark.asyncio
    async def test_session_id_stored_from_output(self, command: Command) -> None:
        config = ExecutorConfig(worktree="/tmp")
        executor = ClaudeCodeExecutor(config)

        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (
            json.dumps({"result": "hi", "session_id": "sess-first"}).encode(),
            b"",
        )
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            await executor.execute(command)

        assert executor.get_session_id("agent-1") == "sess-first"

    @pytest.mark.asyncio
    async def test_reset_session_clears_id(self) -> None:
        executor = ClaudeCodeExecutor(ExecutorConfig())
        executor.set_session_id("agent-1", "sess-abc")
        assert executor.get_session_id("agent-1") == "sess-abc"

        await executor.reset_session("agent-1")
        assert executor.get_session_id("agent-1") is None

    @pytest.mark.asyncio
    async def test_reset_session_noop_for_unknown(self) -> None:
        executor = ClaudeCodeExecutor(ExecutorConfig())
        await executor.reset_session("nonexistent")  # should not raise


class TestParseResult:
    def test_valid_json(self) -> None:
        raw = '{"result": "ok", "cost": 0.01}'
        parsed = ClaudeCodeExecutor.parse_result(raw)
        assert parsed == {"result": "ok", "cost": 0.01}

    def test_invalid_json_raises(self) -> None:
        with pytest.raises(ExecutionError, match="invalid JSON"):
            ClaudeCodeExecutor.parse_result("not json {{{")


class TestWorktreeValidation:
    @pytest.mark.asyncio
    async def test_missing_worktree_raises_execution_error(self) -> None:
        config = ExecutorConfig(worktree="/nonexistent/path/xyz")
        executor = ClaudeCodeExecutor(config)
        cmd = Command.create("agent-1", "do stuff")
        with pytest.raises(ExecutionError, match="worktree path does not exist"):
            await executor.execute(cmd)


class TestExtractText:
    def test_content_array_structure(self) -> None:
        raw = json.dumps({"content": [{"type": "text", "text": "hello world"}]})
        assert ClaudeCodeExecutor._extract_text(raw) == "hello world"

    def test_multiple_text_blocks(self) -> None:
        raw = json.dumps(
            {"content": [{"type": "text", "text": "line1"}, {"type": "text", "text": "line2"}]}
        )
        assert ClaudeCodeExecutor._extract_text(raw) == "line1\nline2"

    def test_result_field_fallback(self) -> None:
        raw = json.dumps({"result": "ok"})
        assert ClaudeCodeExecutor._extract_text(raw) == "ok"

    def test_non_json_passthrough(self) -> None:
        raw = "plain text output"
        assert ClaudeCodeExecutor._extract_text(raw) == "plain text output"

    def test_empty_content_array(self) -> None:
        raw = json.dumps({"content": []})
        assert ClaudeCodeExecutor._extract_text(raw) == raw


class TestExtractSessionId:
    def test_extracts_session_id(self) -> None:
        raw = json.dumps({"result": "ok", "session_id": "sess-123"})
        assert ClaudeCodeExecutor._extract_session_id(raw) == "sess-123"

    def test_returns_none_without_session_id(self) -> None:
        raw = json.dumps({"result": "ok"})
        assert ClaudeCodeExecutor._extract_session_id(raw) is None

    def test_returns_none_for_invalid_json(self) -> None:
        assert ClaudeCodeExecutor._extract_session_id("not json") is None
