"""Claude Code subprocess executor — ExecutorPort implementation."""

import asyncio
import json
import logging
from dataclasses import dataclass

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
    """Execute commands via Claude Code CLI subprocess."""

    def __init__(self, config: ExecutorConfig) -> None:
        self._config = config

    async def execute(self, command: Command) -> str:
        """Run Claude Code in non-interactive mode and return the result.

        Args:
            command: The command entity to execute.

        Returns:
            Stdout output from Claude Code (JSON string).

        Raises:
            ExecutionTimeout: If execution exceeds the configured timeout.
            ExecutionError: If the subprocess exits with a non-zero code.
        """
        args = [
            "claude",
            "--model",
            self._config.model,
            "--print",
            "--output-format",
            "json",
            "-p",
            command.payload,
        ]

        logger.info(
            "executing command=%s agent=%s trace=%s",
            command.id,
            command.target_agent,
            command.trace_id,
        )

        proc = await asyncio.create_subprocess_exec(
            *args,
            cwd=self._config.worktree,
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
            raise ExecutionTimeout(
                f"command {command.id} timed out after {self._config.timeout_sec}s"
            ) from exc

        if proc.returncode != 0:
            error_msg = stderr.decode().strip()
            logger.error(
                "execution failed command=%s rc=%d error=%s",
                command.id,
                proc.returncode,
                error_msg,
            )
            raise ExecutionError(error_msg)

        result = stdout.decode()
        logger.info("execution completed command=%s bytes=%d", command.id, len(result))
        return result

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
