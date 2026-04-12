"""Fulcrum server — starts all subsystems and runs until interrupted."""

import asyncio
import logging
import signal

import uvicorn

from fulcrum.adapters.factory import create_adapters
from fulcrum.adapters.interface.telegram_interface import TelegramInterface
from fulcrum.adapters.interface.websocket_interface import create_app
from fulcrum.config import load_config
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.observe import ObserveAgents

logger = logging.getLogger(__name__)


async def run_server() -> None:
    """Boot all Fulcrum subsystems and run until SIGINT/SIGTERM.

    Starts:
    - FastAPI gateway (HTTP + WebSocket)
    - Telegram bot (if enabled)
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

    dispatch = DispatchCommand(
        message_port=adapters["message_port"],
        persistence_port=adapters["persistence_port"],
    )

    # Observer for agent health monitoring
    observer = ObserveAgents(
        persistence=adapters["persistence_port"],
        heartbeat_interval_sec=config.get("supervisor", {}).get("heartbeat_interval_sec", 15),
    )
    for agent_cfg in config.get("agents", []):
        observer.register(agent_cfg["name"])

    # FastAPI app
    gateway_cfg = config.get("gateway", {})
    app = create_app(dispatch)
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

    tasks = [
        asyncio.create_task(uvi_server.serve(), name="uvicorn"),
        asyncio.create_task(observer.run_loop(), name="observer"),
    ]

    # Wait for shutdown signal
    await stop.wait()

    logger.info("Fulcrum ACP shutting down")
    observer.stop()
    uvi_server.should_exit = True
    if telegram:
        await telegram.stop()

    # Cancel remaining tasks and wait for them to finish
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

    # Close adapter connections (prevents dangling aiosqlite threads)
    await adapters["message_port"].close()
    await adapters["persistence_port"].close()

    logger.info("Fulcrum ACP stopped")
