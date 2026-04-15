"""Tests for CLIInterface adapter and main.py entry point."""

import argparse
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from fulcrum.adapters.interface.cli_interface import (
    CLIInterface,
    _detect_compose_command,
)


@pytest.fixture
def cli() -> CLIInterface:
    return CLIInterface()


@pytest.fixture
def fulcrum_config(tmp_path) -> dict:
    """Minimal fulcrum config for testing."""
    return {
        "broker": {"adapter": "sqlite", "sqlite": {"path": str(tmp_path / "state.db")}},
        "agents": [
            {
                "name": "coder-1",
                "squad": "dev",
                "model": "opus",
                "ralph_loop": {"enabled": True},
            },
            {
                "name": "coder-2",
                "squad": "dev",
                "model": "sonnet",
            },
        ],
    }


class TestCLIStatus:
    @pytest.mark.asyncio
    async def test_status_shows_agents(self, cli, fulcrum_config, capsys) -> None:
        args = argparse.Namespace(command="status")
        load_cfg = "fulcrum.adapters.interface.cli_interface.load_config"
        with patch(load_cfg, return_value=fulcrum_config):
            await cli._cmd_status(args)

        captured = capsys.readouterr()
        assert "Fulcrum ACP Status" in captured.out
        assert "broker: sqlite" in captured.out
        assert "agents: 2" in captured.out
        assert "coder-1" in captured.out
        assert "ralph=on" in captured.out
        assert "coder-2" in captured.out
        assert "ralph=off" in captured.out

    @pytest.mark.asyncio
    async def test_status_missing_config_exits(self, cli) -> None:
        args = argparse.Namespace(command="status")
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                side_effect=FileNotFoundError,
            ),
            pytest.raises(SystemExit, match="1"),
        ):
            await cli._cmd_status(args)


class TestCLISend:
    @pytest.mark.asyncio
    async def test_send_dispatches_command(self, cli, fulcrum_config, capsys) -> None:
        mock_msg = AsyncMock()
        args = argparse.Namespace(command="send", target="coder", payload=["fix", "the", "bug"])

        load_cfg = "fulcrum.adapters.interface.cli_interface.load_config"
        sqlite_msg = "fulcrum.adapters.messaging.sqlite_message.SQLiteMessage"
        with (
            patch(load_cfg, return_value=fulcrum_config),
            patch(sqlite_msg, return_value=mock_msg),
        ):
            await cli._cmd_send(args)

        captured = capsys.readouterr()
        assert "Dispatched command=" in captured.out
        assert "target=coder" in captured.out
        assert "status=DISPATCHED" in captured.out
        mock_msg.publish.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_empty_payload(self, cli, fulcrum_config, capsys) -> None:
        mock_msg = AsyncMock()
        args = argparse.Namespace(command="send", target="coder", payload=["hello"])

        load_cfg = "fulcrum.adapters.interface.cli_interface.load_config"
        sqlite_msg = "fulcrum.adapters.messaging.sqlite_message.SQLiteMessage"
        with (
            patch(load_cfg, return_value=fulcrum_config),
            patch(sqlite_msg, return_value=mock_msg),
        ):
            await cli._cmd_send(args)

        captured = capsys.readouterr()
        assert "Dispatched command=" in captured.out


class TestCLIRestore:
    @pytest.mark.asyncio
    async def test_restore_success(self, cli, capsys) -> None:
        args = argparse.Namespace(
            command="restore",
            repo_url="https://github.com/test/repo.git",
            compose_file="docker-compose.yaml",
        )

        clone_ok = MagicMock(returncode=0, stderr="")
        up_ok = MagicMock(returncode=0, stderr="")
        ps_ok = MagicMock(returncode=0, stdout='[{"State":"running","Health":"healthy"}]')

        call_count = 0

        def mock_run(cmd, **kwargs):
            nonlocal call_count
            call_count += 1
            if "clone" in cmd:
                return clone_ok
            if "up" in cmd:
                return up_ok
            return ps_ok

        detect = "fulcrum.adapters.interface.cli_interface._detect_compose_command"
        with (
            patch(detect, return_value=["docker", "compose"]),
            patch("subprocess.run", side_effect=mock_run),
        ):
            await cli._cmd_restore(args)

        captured = capsys.readouterr()
        assert "Clone complete" in captured.out
        assert "Services started" in captured.out
        assert "healthy" in captured.out.lower()

    @pytest.mark.asyncio
    async def test_restore_clone_failure_exits(self, cli) -> None:
        args = argparse.Namespace(
            command="restore",
            repo_url="https://github.com/bad/repo.git",
            compose_file="docker-compose.yaml",
        )

        clone_fail = MagicMock(returncode=128, stderr="fatal: repo not found")

        with (
            patch("subprocess.run", return_value=clone_fail),
            pytest.raises(SystemExit, match="1"),
        ):
            await cli._cmd_restore(args)

    @pytest.mark.asyncio
    async def test_restore_no_docker_exits(self, cli) -> None:
        args = argparse.Namespace(
            command="restore",
            repo_url="https://github.com/test/repo.git",
            compose_file="docker-compose.yaml",
        )

        clone_ok = MagicMock(returncode=0, stderr="")

        with (
            patch("subprocess.run", return_value=clone_ok),
            patch(
                "fulcrum.adapters.interface.cli_interface._detect_compose_command",
                return_value=None,
            ),
            pytest.raises(SystemExit, match="1"),
        ):
            await cli._cmd_restore(args)


class TestDetectCompose:
    def test_docker_compose_v2(self) -> None:
        with (
            patch("shutil.which", return_value="/usr/bin/docker"),
            patch("subprocess.run", return_value=MagicMock(returncode=0)),
        ):
            assert _detect_compose_command() == ["docker", "compose"]

    def test_docker_compose_v1_fallback(self) -> None:
        def which_side(cmd):
            if cmd == "docker":
                return "/usr/bin/docker"
            if cmd == "docker-compose":
                return "/usr/local/bin/docker-compose"
            return None

        with (
            patch("shutil.which", side_effect=which_side),
            patch("subprocess.run", return_value=MagicMock(returncode=1)),
        ):
            assert _detect_compose_command() == ["docker-compose"]

    def test_no_compose_available(self) -> None:
        with patch("shutil.which", return_value=None):
            assert _detect_compose_command() is None


class TestCLIRun:
    @pytest.mark.asyncio
    async def test_run_dispatches_status(self, cli) -> None:
        args = argparse.Namespace(command="status")
        with patch.object(cli, "_cmd_status", new_callable=AsyncMock) as mock:
            await cli.run(args)
            mock.assert_called_once_with(args)

    @pytest.mark.asyncio
    async def test_run_unknown_command_exits(self, cli) -> None:
        args = argparse.Namespace(command="bogus")
        with pytest.raises(SystemExit, match="1"):
            await cli.run(args)

    @pytest.mark.asyncio
    async def test_receive_not_implemented(self, cli) -> None:
        with pytest.raises(NotImplementedError):
            await cli.receive()


class TestCLIAgent:
    @pytest.fixture
    def mock_client(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.aclose = AsyncMock()
        return client

    @pytest.mark.asyncio
    async def test_agent_list(self, cli, fulcrum_config, mock_client, capsys) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {"name": "a1", "squad": "s1", "model": "opus"},
        ]
        mock_resp.raise_for_status = MagicMock()
        mock_client.get.return_value = mock_resp

        args = argparse.Namespace(command="agent", agent_action="list")
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                return_value=fulcrum_config,
            ),
            patch(
                "fulcrum.adapters.interface.cli_interface._create_api_client",
                return_value=mock_client,
            ),
        ):
            await cli._cmd_agent(args)

        captured = capsys.readouterr()
        assert "a1" in captured.out
        assert "s1" in captured.out

    @pytest.mark.asyncio
    async def test_agent_list_empty(self, cli, fulcrum_config, mock_client, capsys) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []
        mock_resp.raise_for_status = MagicMock()
        mock_client.get.return_value = mock_resp

        args = argparse.Namespace(command="agent", agent_action="list")
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                return_value=fulcrum_config,
            ),
            patch(
                "fulcrum.adapters.interface.cli_interface._create_api_client",
                return_value=mock_client,
            ),
        ):
            await cli._cmd_agent(args)

        captured = capsys.readouterr()
        assert "No agents registered" in captured.out

    @pytest.mark.asyncio
    async def test_agent_add(self, cli, fulcrum_config, mock_client, capsys) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 201
        mock_client.post.return_value = mock_resp

        args = argparse.Namespace(
            command="agent",
            agent_action="add",
            name="new-agent",
            squad="team",
            model="opus",
            worktree="/tmp",
        )
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                return_value=fulcrum_config,
            ),
            patch(
                "fulcrum.adapters.interface.cli_interface._create_api_client",
                return_value=mock_client,
            ),
        ):
            await cli._cmd_agent(args)

        captured = capsys.readouterr()
        assert "added" in captured.out

    @pytest.mark.asyncio
    async def test_agent_remove(self, cli, fulcrum_config, mock_client, capsys) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_client.delete.return_value = mock_resp

        args = argparse.Namespace(command="agent", agent_action="remove", name="old-agent")
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                return_value=fulcrum_config,
            ),
            patch(
                "fulcrum.adapters.interface.cli_interface._create_api_client",
                return_value=mock_client,
            ),
        ):
            await cli._cmd_agent(args)

        captured = capsys.readouterr()
        assert "removed" in captured.out

    @pytest.mark.asyncio
    async def test_agent_remove_not_found(self, cli, fulcrum_config, mock_client) -> None:
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_client.delete.return_value = mock_resp

        args = argparse.Namespace(command="agent", agent_action="remove", name="ghost")
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                return_value=fulcrum_config,
            ),
            patch(
                "fulcrum.adapters.interface.cli_interface._create_api_client",
                return_value=mock_client,
            ),
            pytest.raises(SystemExit, match="1"),
        ):
            await cli._cmd_agent(args)

    @pytest.mark.asyncio
    async def test_agent_connect_error(self, cli, fulcrum_config) -> None:
        mock_client = AsyncMock()
        mock_client.get.side_effect = httpx.ConnectError("refused")
        mock_client.aclose = AsyncMock()

        args = argparse.Namespace(command="agent", agent_action="list")
        with (
            patch(
                "fulcrum.adapters.interface.cli_interface.load_config",
                return_value=fulcrum_config,
            ),
            patch(
                "fulcrum.adapters.interface.cli_interface._create_api_client",
                return_value=mock_client,
            ),
            pytest.raises(SystemExit, match="1"),
        ):
            await cli._cmd_agent(args)


class TestMainEntry:
    def test_no_args_exits(self) -> None:
        from fulcrum.main import cli_entry

        with (
            patch("sys.argv", ["flc"]),
            pytest.raises(SystemExit),
        ):
            cli_entry()

    def test_status_invokes_cli(self) -> None:
        from fulcrum.main import cli_entry

        with (
            patch("sys.argv", ["flc", "status"]),
            patch("asyncio.run") as mock_run,
        ):
            cli_entry()
            mock_run.assert_called_once()
