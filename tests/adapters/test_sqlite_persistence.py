"""Integration tests for SQLitePersistence adapter."""

from fulcrum.adapters.persistence.sqlite_persistence import SQLitePersistence
from fulcrum.domain.agent import AgentStatus
from fulcrum.domain.command import Command, CommandStatus


class TestSQLitePersistenceCommand:
    async def test_save_and_find_command(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            cmd = Command.create("agent-1", "analyze project")
            await persistence.save_command(cmd)

            found = await persistence.find_command(cmd.id)
            assert found is not None
            assert found.id == cmd.id
            assert found.target_agent == "agent-1"
            assert found.payload == "analyze project"
            assert found.status == CommandStatus.PENDING
        finally:
            await persistence.close()

    async def test_find_nonexistent_returns_none(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            found = await persistence.find_command("nonexistent")
            assert found is None
        finally:
            await persistence.close()

    async def test_save_updates_existing(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            cmd = Command.create("agent-1", "task")
            await persistence.save_command(cmd)

            cmd.transition_to(CommandStatus.DISPATCHED)
            await persistence.save_command(cmd)

            found = await persistence.find_command(cmd.id)
            assert found is not None
            assert found.status == CommandStatus.DISPATCHED
        finally:
            await persistence.close()


class TestSQLitePersistenceAgent:
    async def test_save_and_find_agent_status(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            status = AgentStatus(
                name="agent-1",
                squad="mychatbot",
                status="IDLE",
                last_heartbeat="2026-04-12T00:00:00+00:00",
                current_command_id=None,
                iteration_count=0,
                total_commands_processed=5,
                total_failures=1,
            )
            await persistence.save_agent_status(status)

            found = await persistence.find_agent_status("agent-1")
            assert found is not None
            assert found.name == "agent-1"
            assert found.squad == "mychatbot"
            assert found.total_commands_processed == 5
        finally:
            await persistence.close()

    async def test_find_nonexistent_agent_returns_none(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            found = await persistence.find_agent_status("nonexistent")
            assert found is None
        finally:
            await persistence.close()


class TestSQLitePersistenceKV:
    async def test_store_and_fetch_kv(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            await persistence.store_kv("heartbeat:agent-1", {"ts": "2026-04-12T00:00:00"})
            result = await persistence.fetch_kv("heartbeat:agent-1")
            assert result == {"ts": "2026-04-12T00:00:00"}
        finally:
            await persistence.close()

    async def test_fetch_nonexistent_returns_none(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            result = await persistence.fetch_kv("nonexistent")
            assert result is None
        finally:
            await persistence.close()

    async def test_store_overwrites(self, sqlite_config: dict) -> None:
        persistence = SQLitePersistence(sqlite_config)
        try:
            await persistence.store_kv("key", {"v": 1})
            await persistence.store_kv("key", {"v": 2})
            result = await persistence.fetch_kv("key")
            assert result == {"v": 2}
        finally:
            await persistence.close()
