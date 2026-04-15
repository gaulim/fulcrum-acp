"""Tests for SQLitePersistence — agent_configs CRUD."""

import pytest

from fulcrum.adapters.persistence.sqlite_persistence import SQLitePersistence
from fulcrum.domain.agent import AgentConfig


@pytest.fixture
async def persistence(tmp_db_path: str):
    p = SQLitePersistence({"path": tmp_db_path})
    await p._ensure_db()
    yield p
    await p.close()


class TestAgentConfigCRUD:
    @pytest.mark.asyncio
    async def test_save_and_find(self, persistence: SQLitePersistence) -> None:
        config = AgentConfig.create(name="alpha", squad="team-a", model="opus")
        await persistence.save_agent_config(config)
        found = await persistence.find_agent_config("alpha")
        assert found is not None
        assert found.name == "alpha"
        assert found.squad == "team-a"
        assert found.model == "opus"

    @pytest.mark.asyncio
    async def test_find_nonexistent_returns_none(self, persistence: SQLitePersistence) -> None:
        result = await persistence.find_agent_config("ghost")
        assert result is None

    @pytest.mark.asyncio
    async def test_upsert_updates_existing(self, persistence: SQLitePersistence) -> None:
        config = AgentConfig.create(name="alpha", squad="team-a")
        await persistence.save_agent_config(config)
        config.squad = "team-b"
        await persistence.save_agent_config(config)
        found = await persistence.find_agent_config("alpha")
        assert found is not None
        assert found.squad == "team-b"

    @pytest.mark.asyncio
    async def test_delete(self, persistence: SQLitePersistence) -> None:
        config = AgentConfig.create(name="alpha")
        await persistence.save_agent_config(config)
        deleted = await persistence.delete_agent_config("alpha")
        assert deleted is True
        assert await persistence.find_agent_config("alpha") is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent_returns_false(self, persistence: SQLitePersistence) -> None:
        deleted = await persistence.delete_agent_config("ghost")
        assert deleted is False

    @pytest.mark.asyncio
    async def test_list_agents(self, persistence: SQLitePersistence) -> None:
        await persistence.save_agent_config(AgentConfig.create(name="alpha"))
        await persistence.save_agent_config(AgentConfig.create(name="beta"))
        agents = await persistence.list_agent_configs()
        names = {a.name for a in agents}
        assert names == {"alpha", "beta"}

    @pytest.mark.asyncio
    async def test_list_empty(self, persistence: SQLitePersistence) -> None:
        agents = await persistence.list_agent_configs()
        assert agents == []

    @pytest.mark.asyncio
    async def test_ralph_loop_fields_persisted(self, persistence: SQLitePersistence) -> None:
        config = AgentConfig.create(
            name="alpha", ralph_loop_enabled=True, ralph_loop_storage="internal"
        )
        await persistence.save_agent_config(config)
        found = await persistence.find_agent_config("alpha")
        assert found is not None
        assert found.ralph_loop_enabled is True
        assert found.ralph_loop_storage == "internal"
