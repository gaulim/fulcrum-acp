"""Claude Code subprocess executor — ExecutorPort implementation."""

import asyncio
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from fulcrum.domain.command import Command
from fulcrum.domain.exceptions import ExecutionError, ExecutionTimeout
from fulcrum.ports.executor_port import ExecutorPort

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SEC = 300
_DEFAULT_MODEL = "sonnet"


@dataclass
class ExecutorConfig:
    """Configuration for ClaudeCodeExecutor."""

    model: str = _DEFAULT_MODEL
    timeout_sec: int = _DEFAULT_TIMEOUT_SEC
    worktree: str = "."


class ClaudeCodeExecutor(ExecutorPort):
    """Execute commands via Claude Code CLI subprocess.

    Maintains a session_id per agent to support ``--resume`` for
    conversation continuity.  Falls back to a fresh session when
    resume fails.
    """

    def __init__(self, config: ExecutorConfig) -> None:
        self._config = config
        self._session_ids: dict[str, str] = {}

    def set_session_id(self, agent_name: str, session_id: str) -> None:
        """Restore a previously persisted session_id (e.g. after restart)."""
        self._session_ids[agent_name] = session_id

    def get_session_id(self, agent_name: str) -> str | None:
        """Return the current session_id for an agent, if any."""
        return self._session_ids.get(agent_name)

    async def execute(self, command: Command) -> str:
        """Run Claude Code in non-interactive mode and return the result.

        If a session_id exists for the target agent, ``--resume`` is used
        to continue the previous conversation.  On resume failure the
        session_id is discarded and the command is retried without it.

        Returns:
            Extracted text from Claude Code output.

        Raises:
            ExecutionTimeout: If execution exceeds the configured timeout.
            ExecutionError: If the subprocess exits with a non-zero code.
        """
        worktree = Path(self._config.worktree).expanduser()
        if not worktree.is_dir():
            raise ExecutionError(f"worktree path does not exist: {worktree}")

        agent = command.target_agent
        session_id = self._session_ids.get(agent)

        result, new_session_id = await self._run(command, session_id)

        if new_session_id:
            self._session_ids[agent] = new_session_id

        return result

    async def reset_session(self, agent_name: str) -> None:
        """Clear the session_id for an agent (Ralph Loop intentional reset)."""
        removed = self._session_ids.pop(agent_name, None)
        if removed:
            logger.info("session reset agent=%s session=%s", agent_name, removed[:8])

    async def _run(
        self,
        command: Command,
        session_id: str | None,
    ) -> tuple[str, str | None]:
        """Execute the CLI subprocess, with resume fallback.

        Returns:
            (extracted_text, session_id_from_output | None)
        """
        args = self._build_args(command, session_id)

        logger.info(
            "executing command=%s agent=%s trace=%s resume=%s",
            command.id,
            command.target_agent,
            command.trace_id,
            session_id[:8] if session_id else "new",
        )

        stdout, stderr, rc = await self._spawn(args)

        # Resume failure — retry without session
        if rc != 0 and session_id:
            logger.warning(
                "resume failed agent=%s session=%s rc=%d stderr=%s",
                command.target_agent,
                session_id[:8],
                rc,
                stderr.decode().strip()[:300],
            )
            self._session_ids.pop(command.target_agent, None)
            args = self._build_args(command, None)
            stdout, stderr, rc = await self._spawn(args)

        if rc != 0:
            error_msg = stderr.decode().strip()
            logger.error(
                "execution failed command=%s rc=%d error=%s",
                command.id,
                rc,
                error_msg,
            )
            raise ExecutionError(error_msg)

        raw = stdout.decode()
        text = self._extract_text(raw)
        new_session_id = self._extract_session_id(raw)
        logger.info("execution completed command=%s bytes=%d", command.id, len(text))
        return text, new_session_id

    def _build_args(self, command: Command, session_id: str | None) -> list[str]:
        """Build the CLI argument list."""
        args = [
            "claude",
            "--model",
            self._config.model,
            "--output-format",
            "json",
            "--print",
        ]
        if session_id:
            args.extend(["--resume", session_id])
        args.extend(["-p", command.payload])
        return args

    async def _spawn(self, args: list[str]) -> tuple[bytes, bytes, int]:
        """Create subprocess and wait for completion with timeout."""
        worktree = Path(self._config.worktree).expanduser()
        proc = await asyncio.create_subprocess_exec(
            *args,
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=self._config.timeout_sec,
            )
        except TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise ExecutionTimeout(f"command timed out after {self._config.timeout_sec}s") from exc

        return stdout, stderr, proc.returncode

    @staticmethod
    def _extract_text(raw: str) -> str:
        """Extract human-readable text from Claude Code JSON output.

        Handles ``--output-format json`` structure and falls back to raw
        string if parsing fails.
        """
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):  # fmt: skip
            return raw

        # {"content": [{"type": "text", "text": "..."}]}
        if isinstance(data, dict) and "content" in data:
            parts = [
                block.get("text", "")
                for block in data["content"]
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            if parts:
                return "\n".join(parts)

        # {"result": "..."} (test compat)
        if isinstance(data, dict) and "result" in data:
            return str(data["result"])

        return raw

    @staticmethod
    def _extract_session_id(raw: str) -> str | None:
        """Extract session_id from Claude Code JSON output if present."""
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):  # fmt: skip
            return None
        if isinstance(data, dict):
            return data.get("session_id")
        return None

    @staticmethod
    def parse_result(raw: str) -> dict:
        """Parse Claude Code JSON output.

        Args:
            raw: Raw JSON string from Claude Code stdout.

        Returns:
            Parsed dictionary.

        Raises:
            ExecutionError: If the output is not valid JSON.
        """
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ExecutionError(f"invalid JSON output: {exc}") from exc
