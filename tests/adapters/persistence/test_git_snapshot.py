"""Tests for GitSnapshot adapter."""

from pathlib import Path

import pytest

from fulcrum.adapters.persistence.git_snapshot import GitSnapshot


@pytest.fixture
def snapshot(tmp_path: Path) -> GitSnapshot:
    """Create a GitSnapshot with temporary paths."""
    db_path = tmp_path / "state.db"
    db_path.write_text("initial data")
    return GitSnapshot(
        db_path=db_path,
        snapshot_dir=tmp_path / "snapshots",
        interval_min=1,
        retain_count=5,
    )


class TestInitRepo:
    @pytest.mark.asyncio
    async def test_creates_git_repo(self, snapshot: GitSnapshot) -> None:
        await snapshot.init_repo()
        assert (snapshot.snapshot_dir / ".git").exists()

    @pytest.mark.asyncio
    async def test_idempotent_init(self, snapshot: GitSnapshot) -> None:
        await snapshot.init_repo()
        await snapshot.init_repo()
        assert (snapshot.snapshot_dir / ".git").exists()


class TestTakeSnapshot:
    @pytest.mark.asyncio
    async def test_commits_db_file(self, snapshot: GitSnapshot) -> None:
        result = await snapshot.take_snapshot()
        assert result is True
        assert (snapshot.snapshot_dir / "state.db").exists()

    @pytest.mark.asyncio
    async def test_no_commit_when_unchanged(self, snapshot: GitSnapshot) -> None:
        await snapshot.take_snapshot()
        result = await snapshot.take_snapshot()
        assert result is False

    @pytest.mark.asyncio
    async def test_commits_when_db_changes(self, snapshot: GitSnapshot) -> None:
        await snapshot.take_snapshot()
        # Modify the source db
        snapshot._db_path.write_text("modified data")
        result = await snapshot.take_snapshot()
        assert result is True

    @pytest.mark.asyncio
    async def test_missing_db_returns_false(self, tmp_path: Path) -> None:
        snap = GitSnapshot(
            db_path=tmp_path / "nonexistent.db",
            snapshot_dir=tmp_path / "snapshots",
        )
        result = await snap.take_snapshot()
        assert result is False


class TestRestoreLatest:
    @pytest.mark.asyncio
    async def test_restore_copies_file(self, snapshot: GitSnapshot, tmp_path: Path) -> None:
        await snapshot.take_snapshot()
        dest = tmp_path / "restored.db"
        result = await snapshot.restore_latest(dest)
        assert result is True
        assert dest.read_text() == "initial data"

    @pytest.mark.asyncio
    async def test_restore_returns_false_when_no_snapshot(self, tmp_path: Path) -> None:
        snap = GitSnapshot(
            db_path=tmp_path / "state.db",
            snapshot_dir=tmp_path / "empty-snapshots",
        )
        result = await snap.restore_latest(tmp_path / "out.db")
        assert result is False


class TestStop:
    def test_stop_sets_running_false(self, snapshot: GitSnapshot) -> None:
        snapshot._running = True
        snapshot.stop()
        assert snapshot._running is False
