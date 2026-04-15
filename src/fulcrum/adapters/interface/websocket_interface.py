"""FastAPI WebSocket + HTTP interface adapter."""

import json
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from fulcrum.adapters.auth.hmac_auth import HMACAuthMiddleware
from fulcrum.domain.agent import AgentConfig
from fulcrum.ports.interface_port import InterfacePort
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.manage_agents import ManageAgents

logger = logging.getLogger(__name__)


def create_app(
    dispatch: DispatchCommand,
    manage_agents: ManageAgents | None = None,
) -> FastAPI:
    """Build the FastAPI application with all routes and middleware.

    Args:
        dispatch: The dispatch use case for routing commands.
        manage_agents: Optional agent management use case for CRUD endpoints.

    Returns:
        Configured FastAPI application.
    """
    app = FastAPI(title="Fulcrum ACP", version="0.1.0")
    app.add_middleware(HMACAuthMiddleware)

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post("/api/command")
    async def post_command(payload: dict) -> JSONResponse:
        """Accept a command via HTTP POST.

        Body: {"text": "..."}
        """
        text = payload.get("text")
        if not text:
            return JSONResponse(status_code=400, content={"detail": "missing 'text' field"})
        try:
            command = await dispatch.handle(text)
            return JSONResponse(
                status_code=202,
                content={"command_id": command.id, "trace_id": command.trace_id},
            )
        except ValueError as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/api/agents")
    async def list_agents() -> JSONResponse:
        """List all registered agents."""
        if not manage_agents:
            return JSONResponse(status_code=501, content={"detail": "agent management disabled"})
        configs = await manage_agents.list_agents()
        return JSONResponse(content=[c.to_dict() for c in configs])

    @app.post("/api/agents")
    async def add_agent(payload: dict) -> JSONResponse:
        """Add a new agent at runtime."""
        if not manage_agents:
            return JSONResponse(status_code=501, content={"detail": "agent management disabled"})
        name = payload.get("name")
        if not name:
            return JSONResponse(status_code=400, content={"detail": "missing 'name' field"})
        config = AgentConfig.create(
            name=name,
            squad=payload.get("squad", "default"),
            model=payload.get("model", "sonnet"),
            worktree=payload.get("worktree", "."),
        )
        try:
            await manage_agents.add_agent(config)
        except Exception as exc:
            return JSONResponse(status_code=409, content={"detail": str(exc)})
        return JSONResponse(status_code=201, content=config.to_dict())

    @app.delete("/api/agents/{name}")
    async def remove_agent(name: str) -> JSONResponse:
        """Remove an agent at runtime."""
        if not manage_agents:
            return JSONResponse(status_code=501, content={"detail": "agent management disabled"})
        deleted = await manage_agents.remove_agent(name)
        if not deleted:
            return JSONResponse(status_code=404, content={"detail": f"agent not found: {name}"})
        return JSONResponse(content={"deleted": name})

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        """Bidirectional WebSocket for real-time command interaction."""
        await ws.accept()
        logger.info("WebSocket client connected")
        try:
            while True:
                data = await ws.receive_text()
                try:
                    msg = json.loads(data)
                    text = msg.get("text", data)
                except Exception:
                    text = data

                try:
                    command = await dispatch.handle(text)
                    await ws.send_json(
                        {
                            "type": "dispatched",
                            "command_id": command.id,
                            "trace_id": command.trace_id,
                        }
                    )
                except ValueError as exc:
                    await ws.send_json({"type": "error", "detail": str(exc)})
        except WebSocketDisconnect:
            logger.info("WebSocket client disconnected")

    return app


class WebSocketInterface(InterfacePort):
    """InterfacePort implementation backed by FastAPI + uvicorn.

    This adapter owns the FastAPI app and runs uvicorn as an async server.
    """

    def __init__(
        self,
        config: dict,
        dispatch: DispatchCommand,
        manage_agents: ManageAgents | None = None,
    ) -> None:
        self._host = config.get("host", "0.0.0.0")  # nosec B104 — config override
        self._port = config.get("port", 8443)
        self._app = create_app(dispatch, manage_agents)
        self._dispatch = dispatch

    async def start(self) -> None:
        """Start the uvicorn server (non-blocking in a TaskGroup)."""
        import uvicorn

        uvi_config = uvicorn.Config(
            self._app,
            host=self._host,
            port=self._port,
            log_level="info",
        )
        server = uvicorn.Server(uvi_config)
        await server.serve()

    async def receive(self) -> str:
        """Not used — WebSocket handles receive internally."""
        raise NotImplementedError("WebSocket interface uses event-driven receive")

    async def respond(self, message: str) -> None:
        """Not used — WebSocket handles respond internally."""
        raise NotImplementedError("WebSocket interface uses event-driven respond")
