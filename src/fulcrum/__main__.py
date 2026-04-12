"""Entry point for ``python -m fulcrum`` — starts the server by default."""

import asyncio
import sys

# If no args given, default to serve mode
if len(sys.argv) == 1:
    from fulcrum.server import run_server

    asyncio.run(run_server())
else:
    from fulcrum.main import cli_entry

    cli_entry()
