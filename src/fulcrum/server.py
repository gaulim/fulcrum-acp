"""Fulcrum server — starts all subsystems and runs until interrupted."""

import asyncio
import logging
import signal

import uvicorn

from fulcrum.adapters.factory import create_adapters
from fulcrum.adapters.interface.telegram_interface import TelegramInterface
from fulcrum.adapters.interface.websocket_interface import create_app
from fulcrum.config import load_config
from fulcrum.domain.agent import AgentConfig
from fulcrum.domain.command import Command, CommandStatus
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.manage_agents import ManageAgents
from fulcrum.use_cases.observe import ObserveAgents
from fulcrum.use_cases.orchestrate import OrchestrateAgent

logger = logging.getLogger(__name__)


async def run_server() -> None:
    """Boot all Fulcrum subsystems and run until SIGINT/SIGTERM.

    Starts:
    - FastAPI gateway (HTTP + WebSocket)
    - Telegram bot (if enabled)
    - Orchestration loop (subscribe -> execute -> result)
    - Health-check observer loop
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Suppress noisy polling logs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram.ext").setLevel(logging.WARNING)

    config = load_config()
    adapters = create_adapters(config)

    message_port = adapters["message_port"]
    persistence_port = adapters["persistence_port"]
    supervisor = adapters["executor_port"]

    dispatch = DispatchCommand(
        message_port=message_port,
        persistence_port=persistence_port,
    )

    orchestrate = OrchestrateAgent(
        message_port=message_port,
        executor_port=supervisor,
        persistence_port=persistence_port,
    )

    # Observer for agent health monitoring
    observer = ObserveAgents(
        persistence=persistence_port,
        heartbeat_interval_sec=config.get("supervisor", {}).get("heartbeat_interval_sec", 15),
    )

    # ManageAgents — dynamic agent lifecycle
    manage_agents = ManageAgents(
        persistence=persistence_port,
        supervisor=supervisor,
        observer=observer,
        message_port=message_port,
        dispatch=dispatch,
        orchestrate=orchestrate,
    )

    # Hydrate from DB, then seed from YAML if DB is empty
    await manage_agents.load_all_from_db()
    existing = await manage_agents.list_agents()
    if not existing:
        for agent_cfg in config.get("agents", []):
            seed = AgentConfig.create(
                name=agent_cfg["name"],
                squad=agent_cfg.get("squad", "default"),
                model=agent_cfg.get("model", "sonnet"),
                worktree=agent_cfg.get("worktree", "."),
                ralph_loop_enabled=agent_cfg.get("ralph_loop", {}).get("enabled", False),
                ralph_loop_storage=agent_cfg.get("ralph_loop", {}).get("storage", "external"),
            )
            await manage_agents.add_agent(seed)
        if config.get("agents"):
            logger.info("seeded %d agents from YAML config", len(config["agents"]))

    # FastAPI app
    gateway_cfg = config.get("gateway", {})
    app = create_app(dispatch, manage_agents)
    uvi_config = uvicorn.Config(
        app,
        host=gateway_cfg.get("host", "0.0.0.0"),  # nosec B104
        port=gateway_cfg.get("port", 8443),
        log_level="info",
    )
    uvi_server = uvicorn.Server(uvi_config)

    # Telegram bot (optional)
    telegram_cfg = config.get("telegram", {})
    telegram: TelegramInterface | None = None
    if telegram_cfg.get("enabled", False):
        telegram = TelegramInterface(telegram_cfg, dispatch)

    # Orchestration callback — executes command and delivers result
    async def _on_command(command: Command) -> None:
        logger.info(
            "orchestrating command=%s agent=%s",
            command.id[:8],
            command.target_agent,
        )
        await orchestrate.handle_command(command)

        if command.status == CommandStatus.DONE and telegram:
            await telegram.deliver_result(command.id, command.result or "(no output)")
        elif command.status == CommandStatus.FAILED and telegram:
            await telegram.deliver_result(command.id, f"FAILED: {command.error or 'unknown'}")

    # Shutdown event
    stop = asyncio.Event()

    def _signal_handler() -> None:
        logger.info("shutdown signal received")
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    logger.info("Fulcrum ACP starting")

    if telegram:
        await telegram.start()
        logger.info("Telegram bot started")

    # Start core loops (agent subscribe tasks managed by ManageAgents)
    tasks = [
        asyncio.create_task(uvi_server.serve(), name="uvicorn"),
        asyncio.create_task(observer.run_loop(), name="observer"),
    ]

    logger.info("Fulcrum ACP core loops started")

    # Wait for shutdown signal
    await stop.wait()

    logger.info("Fulcrum ACP shutting down")
    observer.stop()
    uvi_server.should_exit = True
    if telegram:
        await telegram.stop()

    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

    await message_port.close()
    await persistence_port.close()

    logger.info("Fulcrum ACP stopped")
