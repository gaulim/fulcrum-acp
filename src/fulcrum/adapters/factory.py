"""DI container — Config to adapter assembly."""

import logging

from fulcrum.adapters.executor.supervisor import Supervisor, SupervisorConfig
from fulcrum.adapters.messaging.redis_message import RedisMessage
from fulcrum.adapters.messaging.sqlite_message import SQLiteMessage
from fulcrum.adapters.persistence.git_snapshot import GitSnapshot
from fulcrum.adapters.persistence.sqlite_persistence import SQLitePersistence

logger = logging.getLogger(__name__)


def create_adapters(config: dict) -> dict:
    """Read config and create the appropriate adapter instances.

    Agent registration is handled by ManageAgents at startup, not here.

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
        message_port = RedisMessage(config["broker"]["redis"])
        persistence_port = SQLitePersistence(config["broker"]["sqlite"])
    else:
        raise ValueError(f"Unknown broker adapter: {adapter_type}")

    # Supervisor — agents registered dynamically via ManageAgents
    supervisor = Supervisor(SupervisorConfig())

    # GitSnapshot for state.db backup
    backup_cfg = config.get("backup", {}).get("snapshot", {})
    git_snapshot = None
    if backup_cfg.get("enabled", False):
        git_snapshot = GitSnapshot(
            db_path=config["broker"]["sqlite"]["path"],
            interval_min=backup_cfg.get("interval_min", 5),
            retain_count=backup_cfg.get("retain_count", 48),
        )

    return {
        "message_port": message_port,
        "persistence_port": persistence_port,
        "executor_port": supervisor,
        "git_snapshot": git_snapshot,
    }
