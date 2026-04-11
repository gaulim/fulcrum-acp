# Architecture

Fulcrum ACP follows a **Clean Architecture** with four concentric layers.
Dependencies always point inward: adapters depend on ports, ports depend on
use cases, use cases depend on domain. The domain layer has zero external
dependencies.

## Layer Overview

```text
Adapters  (external world — swappable implementations)
    |  implements
Ports     (abstract interfaces — ABCs)
    |  depends on
Use Cases (application logic — orchestration)
    |  depends on
Domain    (pure business rules — zero dependencies)
```

## Domain Layer

Pure Python dataclasses and enums with no imports beyond the standard library.

| Module | Responsibility |
| ------ | ------ |
| `command.py` | Command entity with deterministic state machine (PENDING -> DISPATCHED -> RUNNING -> DONE/FAILED) |
| `agent.py` | Agent and Squad entities, AgentStatus |
| `events.py` | Domain events (CommandDispatched, CommandCompleted, etc.) |
| `exceptions.py` | Custom domain exceptions |

## Use Cases Layer

Application logic that coordinates ports. Never imports adapters directly.

| Module | Responsibility |
| ------ | ------ |
| `dispatch.py` | Parse `#agent payload` syntax, create Command, route via MessagePort |
| `orchestrate.py` | Execute commands via ExecutorPort, collect results, manage Ralph Loop |
| `observe.py` | Heartbeat monitoring, mark stale agents as UNREACHABLE |
| `recover.py` | Ralph Loop checkpoint/restore via WorkspacePort |

## Ports Layer (ABCs)

| Port | Methods | Adapters |
| ------ | ------ | ------ |
| `InterfacePort` | `receive()`, `respond()` | Telegram, WebSocket, CLI |
| `MessagePort` | `publish()`, `subscribe()`, `update_status()` | SQLiteMessage, RedisMessage |
| `ExecutorPort` | `execute()`, `cancel()` | ClaudeCodeExecutor (via Supervisor) |
| `PersistencePort` | `save_command()`, `find_command()`, `save_agent_status()`, etc. | SQLitePersistence |
| `WorkspacePort` | `save_checkpoint()`, `load_latest_checkpoint()`, etc. | FileWorkspace |

## Adapters Layer

Concrete implementations that connect to external systems.

### Interface Adapters

- **TelegramInterface** — Telegram Bot API via python-telegram-bot. Event-driven
  message handling with chat ACL.
- **WebSocketInterface** — FastAPI WebSocket with HMAC-SHA256 authentication.
- **CLIInterface** — `flc` command-line tool (`status`, `send`, `restore`).

### Messaging Adapters

- **SQLiteMessage** — WAL-mode SQLite with polling. Default for single-machine
  deployments.
- **RedisMessage** — Redis Streams with consumer groups. For multi-machine
  scaling.

Switching adapters requires only a config change in `fulcrum.yaml`:

```yaml
broker:
  adapter: "sqlite"   # or "redis"
```

### Executor Adapters

- **ClaudeCodeExecutor** — Runs `claude --print` as a subprocess.
- **Supervisor** — Manages multiple executors with restart policy, heartbeat,
  and max-restart limits.

### Persistence Adapters

- **SQLitePersistence** — Command and agent status storage in SQLite.
- **GitSnapshot** — Periodic git-commit backup of the state database.

### Workspace Adapters

- **FileWorkspace** — External memory storage for Ralph Loop
  (progress log, tasks, checkpoints).

## Key Design Decisions

1. **Deterministic orchestration** — Routing and state management use zero LLM
   tokens. All decisions are rule-based.
2. **Ralph Loop** — Agents reset their Claude Code session after N iterations,
   restoring external memory to prevent context window degradation.
3. **State externalization** — All state lives in SQLite + Git, never in the
   context window.
4. **Graceful degradation** — Message adapter failure falls back to local queue.
5. **Config-driven adapter swap** — One YAML line switches between SQLite and
   Redis brokers.

## Deployment

```text
Docker Compose
  fulcrum   (Python 3.14 + claude CLI)
  redis     (optional, profile: redis)
```

- Default: SQLite broker, single container
- Scaled: Redis broker, `docker compose --profile redis up`
- Restore: `flc restore <repo_url>` clones + brings up services + healthcheck

## Directory Structure

```text
src/fulcrum/
  domain/         # Pure business rules
  ports/          # Abstract interfaces (ABCs)
  use_cases/      # Application logic
  adapters/       # External implementations
    auth/         # HMAC authentication
    executor/     # Claude Code subprocess + Supervisor
    interface/    # Telegram, WebSocket, CLI
    messaging/    # SQLite, Redis message brokers
    persistence/  # SQLite state, Git snapshot
    workspace/    # File-based external memory
  config.py       # YAML config loader
  main.py         # CLI entry point
```
