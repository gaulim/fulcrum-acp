"""Tests for AgentConfig domain entity."""

from fulcrum.domain.agent import AgentConfig


class TestAgentConfigCreate:
    def test_create_sets_timestamps(self) -> None:
        config = AgentConfig.create(name="alpha")
        assert config.name == "alpha"
        assert config.created_at != ""
        assert config.updated_at != ""

    def test_create_defaults(self) -> None:
        config = AgentConfig.create(name="alpha")
        assert config.squad == "default"
        assert config.model == "sonnet"
        assert config.worktree == "."
        assert config.ralph_loop_enabled is False
        assert config.ralph_loop_storage == "external"

    def test_create_custom_values(self) -> None:
        config = AgentConfig.create(
            name="beta",
            squad="team-a",
            model="opus",
            worktree="/tmp/proj",
            ralph_loop_enabled=True,
            ralph_loop_storage="internal",
        )
        assert config.squad == "team-a"
        assert config.model == "opus"
        assert config.worktree == "/tmp/proj"
        assert config.ralph_loop_enabled is True
        assert config.ralph_loop_storage == "internal"


class TestAgentConfigSerialization:
    def test_to_dict(self) -> None:
        config = AgentConfig.create(name="alpha", squad="s1")
        d = config.to_dict()
        assert d["name"] == "alpha"
        assert d["squad"] == "s1"
        assert "created_at" in d
        assert "updated_at" in d

    def test_from_dict(self) -> None:
        data = {
            "name": "alpha",
            "squad": "s1",
            "model": "opus",
            "worktree": "/proj",
            "ralph_loop_enabled": True,
            "ralph_loop_storage": "internal",
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00",
        }
        config = AgentConfig.from_dict(data)
        assert config.name == "alpha"
        assert config.ralph_loop_enabled is True

    def test_from_dict_defaults(self) -> None:
        config = AgentConfig.from_dict({"name": "alpha"})
        assert config.squad == "default"
        assert config.model == "sonnet"
        assert config.ralph_loop_enabled is False

    def test_roundtrip(self) -> None:
        original = AgentConfig.create(name="alpha", squad="team-a", model="opus")
        restored = AgentConfig.from_dict(original.to_dict())
        assert restored.name == original.name
        assert restored.squad == original.squad
        assert restored.model == original.model
