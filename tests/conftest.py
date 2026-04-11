"""Shared pytest fixtures."""

from pathlib import Path

import pytest


@pytest.fixture
def tmp_db_path(tmp_path: Path) -> str:
    """Provide a temporary SQLite database path."""
    return str(tmp_path / "test_state.db")


@pytest.fixture
def sqlite_config(tmp_db_path: str) -> dict:
    """Provide a minimal SQLite broker config for testing."""
    return {"path": tmp_db_path, "poll_interval_ms": 50}
