"""FastAPI WebSocket + HTTP interface adapter."""

import json
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from fulcrum.adapters.auth.hmac_auth import HMACAuthMiddleware
from fulcrum.ports.interface_port import InterfacePort
from fulcrum.use_cases.dispatch import DispatchCommand

logger = logging.getLogger(__name__)


def create_app(dispatch: DispatchCommand) -> FastAPI:
    """Build the FastAPI application with all routes and middleware.

    Args:
        dispatch: The dispatch use case for routing commands.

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

    def __init__(self, config: dict, dispatch: DispatchCommand) -> None:
        self._host = config.get("host", "0.0.0.0")  # nosec B104 — config override
        self._port = config.get("port", 8443)
        self._app = create_app(dispatch)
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
