"""CLI entry point for the ``flc`` command."""

import argparse
import asyncio
import sys

from dotenv import load_dotenv

from fulcrum.adapters.interface.cli_interface import CLIInterface


def cli_entry() -> None:
    """Parse arguments and dispatch to the appropriate CLI subcommand."""
    load_dotenv()
    parser = argparse.ArgumentParser(
        prog="flc",
        description="Fulcrum ACP — Agent Control Plane CLI",
    )
    sub = parser.add_subparsers(dest="command")

    # flc serve
    sub.add_parser("serve", help="Start the Fulcrum server (API + Telegram + Supervisor)")

    # flc status
    sub.add_parser("status", help="Show system and agent status")

    # flc send <target> <payload>
    send_parser = sub.add_parser("send", help="Send a command to an agent")
    send_parser.add_argument("target", help="Target agent name (or #agent payload)")
    send_parser.add_argument("payload", nargs="*", help="Command payload")

    # flc restore <repo_url>
    restore_parser = sub.add_parser("restore", help="Restore system from git repo")
    restore_parser.add_argument("repo_url", help="Git repository URL to clone")
    restore_parser.add_argument(
        "--compose-file",
        default="docker-compose.yaml",
        help="Docker Compose file path (default: docker-compose.yaml)",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    if args.command == "serve":
        from fulcrum.server import run_server

        asyncio.run(run_server())
    else:
        cli = CLIInterface()
        asyncio.run(cli.run(args))
