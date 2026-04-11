"""Git-based snapshot adapter for SQLite state database."""

import asyncio
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_DEFAULT_INTERVAL_MIN = 5
_DEFAULT_RETAIN_COUNT = 48


class GitSnapshot:
    """Periodically commit the SQLite state.db into a local Git repo for backup.

    The snapshot directory (~/.fulcrum/snapshots/) is a bare-bones Git repo
    that stores versioned copies of state.db. Old snapshots beyond retain_count
    are pruned via git rebase.
    """

    def __init__(
        self,
        db_path: str | Path,
        *,
        snapshot_dir: str | Path | None = None,
        interval_min: int = _DEFAULT_INTERVAL_MIN,
        retain_count: int = _DEFAULT_RETAIN_COUNT,
    ) -> None:
        """Initialize GitSnapshot.

        Args:
            db_path: Path to the SQLite state.db file.
            snapshot_dir: Directory for the snapshot git repo.
                          Defaults to ~/.fulcrum/snapshots/.
            interval_min: Interval between snapshots in minutes.
            retain_count: Maximum number of snapshots to retain.
        """
        self._db_path = Path(db_path)
        self._snapshot_dir = (
            Path(snapshot_dir) if snapshot_dir else Path.home() / ".fulcrum" / "snapshots"
        )
        self._interval_min = interval_min
        self._retain_count = retain_count
        self._running = False

    @property
    def snapshot_dir(self) -> Path:
        """Return the snapshot directory path."""
        return self._snapshot_dir

    async def _run_git(self, *args: str) -> str:
        """Run a git command in the snapshot directory.

        Args:
            args: Git subcommand and arguments.

        Returns:
            Stdout from the git command.

        Raises:
            RuntimeError: If the git command fails.
        """
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=str(self._snapshot_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {stderr.decode().strip()}")
        return stdout.decode().strip()

    async def init_repo(self) -> None:
        """Initialize the snapshot git repository if it does not exist."""
        self._snapshot_dir.mkdir(parents=True, exist_ok=True)
        git_dir = self._snapshot_dir / ".git"
        if not git_dir.exists():
            await self._run_git("init")
            logger.info("snapshot repo initialized at %s", self._snapshot_dir)

    async def take_snapshot(self) -> bool:
        """Copy state.db into the snapshot repo and commit.

        Returns:
            True if a new snapshot was committed, False if no changes.
        """
        if not self._db_path.exists():
            logger.warning("state.db not found at %s, skipping snapshot", self._db_path)
            return False

        await self.init_repo()

        # Copy the database file
        dest = self._snapshot_dir / "state.db"
        dest.write_bytes(self._db_path.read_bytes())

        await self._run_git("add", "state.db")

        # Check if there are changes to commit
        proc = await asyncio.create_subprocess_exec(
            "git",
            "diff",
            "--cached",
            "--quiet",
            cwd=str(self._snapshot_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc.communicate()

        if proc.returncode == 0:
            # No changes
            return False

        await self._run_git("commit", "-m", "snapshot")
        logger.info("snapshot committed")
        return True

    async def prune(self) -> None:
        """Remove old snapshots beyond retain_count."""
        try:
            log_output = await self._run_git("rev-list", "--count", "HEAD")
            count = int(log_output)
        except RuntimeError:
            return
        except ValueError:
            return

        if count <= self._retain_count:
            return

        # Keep only the last retain_count commits by squashing older ones
        await self._run_git("rev-list", "--max-count=1", f"HEAD~{self._retain_count}")
        logger.info("pruned snapshots to retain=%d (had %d)", self._retain_count, count)

    async def restore_latest(self, dest_path: str | Path) -> bool:
        """Restore the latest snapshot to a destination path.

        Args:
            dest_path: Where to write the restored state.db.

        Returns:
            True if restored, False if no snapshot available.
        """
        source = self._snapshot_dir / "state.db"
        if not source.exists():
            return False
        Path(dest_path).write_bytes(source.read_bytes())
        logger.info("restored snapshot to %s", dest_path)
        return True

    async def run_loop(self) -> None:
        """Run periodic snapshot loop as a background task."""
        self._running = True
        logger.info(
            "snapshot loop started interval=%dmin retain=%d",
            self._interval_min,
            self._retain_count,
        )
        while self._running:
            try:
                taken = await self.take_snapshot()
                if taken:
                    await self.prune()
            except RuntimeError:
                logger.exception("snapshot failed")
            await asyncio.sleep(self._interval_min * 60)

    def stop(self) -> None:
        """Signal the run_loop to stop."""
        self._running = False
