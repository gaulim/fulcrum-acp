"""Tests for fulcrum.yaml config parser."""

from pathlib import Path

import pytest

from fulcrum.config import _expand_env_vars, _expand_recursive, load_config


class TestExpandEnvVars:
    def test_expands_known_var(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MY_VAR", "hello")
        assert _expand_env_vars("${MY_VAR}") == "hello"

    def test_expands_multiple_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("A", "1")
        monkeypatch.setenv("B", "2")
        assert _expand_env_vars("${A}-${B}") == "1-2"

    def test_raises_on_missing_var(self) -> None:
        with pytest.raises(KeyError, match="DEFINITELY_NOT_SET"):
            _expand_env_vars("${DEFINITELY_NOT_SET}")

    def test_no_vars_unchanged(self) -> None:
        assert _expand_env_vars("plain text") == "plain text"


class TestExpandRecursive:
    def test_expands_nested_dict(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DB_PATH", "/data/state.db")
        result = _expand_recursive({"broker": {"path": "${DB_PATH}"}})
        assert result == {"broker": {"path": "/data/state.db"}}

    def test_expands_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ITEM", "x")
        result = _expand_recursive(["${ITEM}", "static"])
        assert result == ["x", "static"]

    def test_expands_home_tilde(self) -> None:
        result = _expand_recursive("~/projects")
        home = str(Path.home())
        assert result == f"{home}/projects"

    def test_leaves_non_strings_intact(self) -> None:
        assert _expand_recursive(42) == 42
        assert _expand_recursive(True) is True


class TestLoadConfig:
    def test_loads_valid_yaml(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FULCRUM_HOME", "/tmp/fulcrum")
        monkeypatch.setenv("FULCRUM_HMAC_SECRET", "test-secret")
        monkeypatch.setenv("FULCRUM_TELEGRAM_TOKEN", "test-token")

        config_file = tmp_path / "fulcrum.yaml"
        config_file.write_text(
            'broker:\n  adapter: sqlite\n  sqlite:\n    path: "${FULCRUM_HOME}/state.db"\n'
        )

        config = load_config(config_file)
        assert config["broker"]["adapter"] == "sqlite"
        assert config["broker"]["sqlite"]["path"] == "/tmp/fulcrum/state.db"

    def test_raises_on_missing_file(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/fulcrum.yaml")
