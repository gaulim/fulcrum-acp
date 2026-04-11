# Fulcrum — Agent Control Plane

> Agent Control Plane from your palm

Fulcrum is an agent orchestrator that lets you command multiple Claude Code instances
from Telegram, with offline resilience and swappable message brokers.

## Features

- **Deterministic Orchestration** — routing and state management with zero LLM tokens
- **Port/Adapter Architecture** — swap SQLite for Redis with a single config change
- **Ralph Loop** — periodic session resets with external memory restoration
- **Crash Recovery** — automatic agent restart with unprocessed command replay
- **Telegram Interface** — command agents from your phone with `#agent-name message`

## Quick Start

```bash
# Clone
git clone https://github.com/your-username/fulcrum-acp.git
cd fulcrum-acp

# Setup
cp .env.example .env
# Edit .env with your actual values

# Install (requires Python 3.14+ and uv)
uv sync --all-extras

# Run tests
uv run pytest

# Start
uv run flc
```

## Architecture

Clean Architecture with 4 layers:

```text
Adapters → Ports → Use Cases → Domain
```

Dependencies always point inward. Domain has zero external dependencies.

See [docs/fulcrum-prd.md](docs/fulcrum-prd.md) for the full specification.

## Tech Stack

- Python 3.14+ (asyncio)
- FastAPI + uvicorn
- SQLite (WAL mode) + aiosqlite
- python-telegram-bot
- Redis (optional, for multi-PC scaling)

## License

[Apache License 2.0](LICENSE)

## Disclaimer

This project is not affiliated with [Fulcrum](https://www.fulcrumapp.com/) (mobile data collection platform).
