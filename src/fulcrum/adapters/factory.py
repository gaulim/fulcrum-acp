"""DI container — Config to adapter assembly."""

import logging

from fulcrum.adapters.executor.claude_executor import ClaudeCodeExecutor, ExecutorConfig
from fulcrum.adapters.executor.supervisor import Supervisor, SupervisorConfig
from fulcrum.adapters.messaging.sqlite_message import SQLiteMessage
from fulcrum.adapters.persistence.sqlite_persistence import SQLitePersistence

logger = logging.getLogger(__name__)


def create_adapters(config: dict) -> dict:
    """Read config and create the appropriate adapter instances.

    Args:
        config: Parsed fulcrum.yaml configuration.

    Returns:
        Dictionary of port name to adapter instance.

    Raises:
        ValueError: If an unknown adapter type is specified.
    """
    adapter_type = config["broker"]["adapter"]

    if adapter_type == "sqlite":
        message_port = SQLiteMessage(config["broker"]["sqlite"])
        persistence_port = SQLitePersistence(config["broker"]["sqlite"])
    elif adapter_type == "redis":
        raise NotImplementedError("Redis adapter is planned for Sprint 6")
    else:
        raise ValueError(f"Unknown broker adapter: {adapter_type}")

    # Executor + Supervisor
    supervisor = Supervisor(SupervisorConfig())
    for agent_cfg in config.get("agents", []):
        executor = ClaudeCodeExecutor(
            ExecutorConfig(
                model=agent_cfg.get("model", "sonnet"),
                worktree=agent_cfg.get("worktree", "."),
            )
        )
        supervisor.register(agent_cfg["name"], agent_cfg.get("squad", "default"), executor)

    return {
        "message_port": message_port,
        "persistence_port": persistence_port,
        "executor_port": supervisor,
    }
