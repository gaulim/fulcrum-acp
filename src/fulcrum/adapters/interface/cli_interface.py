"""CLI interface adapter — ``flc status``, ``flc send``, ``flc restore``, ``flc agent``."""

import argparse
import asyncio
import logging
import shutil
import subprocess
import sys

import httpx

from fulcrum.config import load_config
from fulcrum.domain.command import CommandStatus
from fulcrum.ports.interface_port import InterfacePort

logger = logging.getLogger(__name__)

_HEALTHCHECK_TIMEOUT_SEC = 120
_HEALTHCHECK_POLL_SEC = 5


class CLIInterface(InterfacePort):
    """InterfacePort implementation for the ``flc`` CLI tool.

    Unlike Telegram/WebSocket, the CLI is request-response:
    one command in, one result out, then exit.
    """

    async def receive(self) -> str:
        """Not used — CLI receives via argparse in main.py."""
        raise NotImplementedError("CLI uses argparse-based receive")

    async def respond(self, message: str) -> None:
        """Print a message to stdout."""
        print(message)

    async def run(self, args: argparse.Namespace) -> None:
        """Dispatch to the appropriate subcommand handler.

        Args:
            args: Parsed argparse namespace from main.py.
        """
        handler = {
            "status": self._cmd_status,
            "send": self._cmd_send,
            "restore": self._cmd_restore,
            "agent": self._cmd_agent,
        }.get(args.command)

        if handler is None:
            await self.respond(f"Unknown command: {args.command}")
            sys.exit(1)

        await handler(args)

    async def _cmd_status(self, _args: argparse.Namespace) -> None:
        """Show system and agent status from config + persistence."""
        try:
            config = load_config()
        except FileNotFoundError:
            await self.respond("ERROR: fulcrum.yaml not found")
            sys.exit(1)

        broker = config["broker"]["adapter"]
        agents = config.get("agents", [])

        lines = [
            "Fulcrum ACP Status",
            f"  broker: {broker}",
            f"  agents: {len(agents)}",
        ]
        for agent in agents:
            squad = agent.get("squad", "-")
            model = agent.get("model", "sonnet")
            ralph = "on" if agent.get("ralph_loop", {}).get("enabled") else "off"
            lines.append(f"    - {agent['name']}  squad={squad}  model={model}  ralph={ralph}")

        await self.respond("\n".join(lines))

    async def _cmd_send(self, args: argparse.Namespace) -> None:
        """Send a command to an agent via the configured message adapter.

        Creates a Command directly and publishes it through the message port,
        avoiding dual-connection issues when persistence and messaging share
        the same SQLite database.
        """
        from fulcrum.adapters.messaging.sqlite_message import SQLiteMessage
        from fulcrum.domain.command import Command

        try:
            config = load_config()
        except FileNotFoundError:
            await self.respond("ERROR: fulcrum.yaml not found")
            sys.exit(1)

        payload_parts = args.payload or []
        payload = " ".join(payload_parts)
        command = Command.create(target=args.target, payload=payload)

        adapter_type = config["broker"]["adapter"]
        if adapter_type == "sqlite":
            message_port = SQLiteMessage(config["broker"]["sqlite"])
        elif adapter_type == "redis":
            from fulcrum.adapters.messaging.redis_message import RedisMessage

            message_port = RedisMessage(config["broker"]["redis"])
        else:
            await self.respond(f"ERROR: Unknown broker adapter: {adapter_type}")
            sys.exit(1)

        command.transition_to(CommandStatus.DISPATCHED)
        await message_port.publish(f"agent:{args.target}", command)
        await message_port.close()

        await self.respond(
            f"Dispatched command={command.id}\n"
            f"  target={command.target_agent}\n"
            f"  trace_id={command.trace_id}\n"
            f"  status={command.status.value}"
        )

    async def _cmd_agent(self, args: argparse.Namespace) -> None:
        """Manage agents via the REST API (server must be running)."""
        try:
            config = load_config()
        except FileNotFoundError:
            await self.respond("ERROR: fulcrum.yaml not found")
            sys.exit(1)

        gateway = config.get("gateway", {})
        base = f"http://{gateway.get('host', '127.0.0.1')}:{gateway.get('port', 8443)}"
        client = _create_api_client(base)

        action = args.agent_action
        try:
            if action == "list":
                resp = await client.get("/api/agents")
                resp.raise_for_status()
                agents = resp.json()
                if not agents:
                    await self.respond("No agents registered.")
                    return
                lines = [f"{'NAME':<16} {'SQUAD':<16} {'MODEL':<8}"]
                for a in agents:
                    lines.append(
                        f"{a['name']:<16} {a.get('squad', '-'):<16} {a.get('model', '-'):<8}"
                    )
                await self.respond("\n".join(lines))

            elif action == "add":
                body = {
                    "name": args.name,
                    "squad": args.squad,
                    "model": args.model,
                    "worktree": args.worktree,
                }
                resp = await client.post("/api/agents", json=body)
                if resp.status_code == 201:
                    await self.respond(f"Agent '{args.name}' added.")
                elif resp.status_code == 409:
                    await self.respond(f"ERROR: {resp.json().get('detail', 'conflict')}")
                    sys.exit(1)
                else:
                    resp.raise_for_status()

            elif action == "remove":
                resp = await client.delete(f"/api/agents/{args.name}")
                if resp.status_code == 200:
                    await self.respond(f"Agent '{args.name}' removed.")
                elif resp.status_code == 404:
                    await self.respond(f"ERROR: agent not found: {args.name}")
                    sys.exit(1)
                else:
                    resp.raise_for_status()

        except httpx.ConnectError:
            await self.respond("ERROR: cannot connect to server. Is 'flc serve' running?")
            sys.exit(1)
        finally:
            await client.aclose()

    async def _cmd_restore(self, args: argparse.Namespace) -> None:
        """Restore system: git clone + docker compose up + healthcheck.

        Args:
            args: Must contain repo_url and compose_file attributes.
        """
        repo_url: str = args.repo_url
        compose_file: str = args.compose_file

        # Step 1: git clone
        await self.respond(f"Cloning {repo_url} ...")
        clone_result = await asyncio.to_thread(
            subprocess.run,
            ["git", "clone", "--depth", "1", repo_url, "fulcrum-restore"],
            capture_output=True,
            text=True,
        )
        if clone_result.returncode != 0:
            await self.respond(f"ERROR: git clone failed\n{clone_result.stderr}")
            sys.exit(1)

        await self.respond("Clone complete.")

        # Step 2: docker compose up
        compose_cmd = _detect_compose_command()
        if compose_cmd is None:
            await self.respond("ERROR: docker compose not found")
            sys.exit(1)

        await self.respond("Starting services ...")
        up_result = await asyncio.to_thread(
            subprocess.run,
            [*compose_cmd, "-f", f"fulcrum-restore/{compose_file}", "up", "-d"],
            capture_output=True,
            text=True,
        )
        if up_result.returncode != 0:
            await self.respond(f"ERROR: docker compose up failed\n{up_result.stderr}")
            sys.exit(1)

        await self.respond("Services started.")

        # Step 3: healthcheck
        await self.respond("Waiting for healthcheck ...")
        healthy = await _wait_for_health(compose_cmd, compose_file)
        if healthy:
            await self.respond("Restore complete. System healthy.")
        else:
            await self.respond(
                f"WARNING: healthcheck timed out after {_HEALTHCHECK_TIMEOUT_SEC}s. "
                "Services may still be starting."
            )


def _detect_compose_command() -> list[str] | None:
    """Detect whether ``docker compose`` (v2) or ``docker-compose`` (v1) is available.

    Returns:
        Command list for compose, or None if neither is found.
    """
    if shutil.which("docker"):
        result = subprocess.run(
            ["docker", "compose", "version"],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return ["docker", "compose"]

    if shutil.which("docker-compose"):
        return ["docker-compose"]

    return None


def _create_api_client(base_url: str) -> httpx.AsyncClient:
    """Create an httpx client with HMAC auth event hook."""
    import os
    import time

    from fulcrum.adapters.auth.hmac_auth import compute_signature

    signing_key = os.environ.get("FULCRUM_HMAC_SECRET", "").encode()

    async def _sign_request(request: httpx.Request) -> None:
        body = request.content or b""
        ts = str(int(time.time()))
        sig = compute_signature(signing_key, ts, body)
        request.headers["X-Signature"] = sig
        request.headers["X-Timestamp"] = ts

    return httpx.AsyncClient(
        base_url=base_url,
        event_hooks={"request": [_sign_request]},
    )


async def _wait_for_health(
    compose_cmd: list[str],
    compose_file: str,
) -> bool:
    """Poll ``docker compose ps`` until all services are healthy or timeout.

    Args:
        compose_cmd: Docker compose command prefix.
        compose_file: Path to compose file.

    Returns:
        True if all services report healthy within the timeout.
    """
    elapsed = 0
    while elapsed < _HEALTHCHECK_TIMEOUT_SEC:
        result = await asyncio.to_thread(
            subprocess.run,
            [*compose_cmd, "-f", f"fulcrum-restore/{compose_file}", "ps", "--format", "json"],
            capture_output=True,
            text=True,
        )
        output = result.stdout.strip()
        if output and '"unhealthy"' not in output and '"starting"' not in output:
            return True

        await asyncio.sleep(_HEALTHCHECK_POLL_SEC)
        elapsed += _HEALTHCHECK_POLL_SEC

    return False
