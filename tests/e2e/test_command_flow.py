"""E2E test: WebSocket -> Dispatch -> MessagePort -> (mock) Executor -> result.

Validates the full command flow from interface to execution layer.
"""

import time
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from fulcrum.adapters.auth.hmac_auth import compute_signature
from fulcrum.adapters.interface.websocket_interface import create_app
from fulcrum.domain.command import CommandStatus
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand

_TEST_KEY = b"e2e-test-signing-key"


def _sign(body: bytes) -> dict[str, str]:
    ts = str(int(time.time()))
    sig = compute_signature(_TEST_KEY, ts, body)
    return {"X-Signature": sig, "X-Timestamp": ts}


@pytest.fixture
def message_port() -> AsyncMock:
    return AsyncMock(spec=MessagePort)


@pytest.fixture
def persistence_port() -> AsyncMock:
    return AsyncMock(spec=PersistencePort)


@pytest.fixture
def dispatch(message_port: AsyncMock, persistence_port: AsyncMock) -> DispatchCommand:
    return DispatchCommand(message_port, persistence_port)


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, dispatch: DispatchCommand):
    monkeypatch.setenv("FULCRUM_HMAC_SECRET", _TEST_KEY.decode())
    return create_app(dispatch)


class TestCommandFlowE2E:
    """Full command flow: HTTP POST -> Dispatch -> MessagePort publish."""

    @pytest.mark.asyncio
    async def test_http_command_reaches_message_port(self, app, message_port: AsyncMock) -> None:
        body = b'{"text": "#coder analyze src/"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)

        assert resp.status_code == 202

        # Verify command was published to the correct agent channel
        message_port.publish.assert_called_once()
        channel, command = message_port.publish.call_args[0]
        assert channel == "agent:coder"
        assert command.target_agent == "coder"
        assert command.payload == "analyze src/"
        assert command.status == CommandStatus.DISPATCHED

    @pytest.mark.asyncio
    async def test_http_command_persisted(self, app, persistence_port: AsyncMock) -> None:
        body = b'{"text": "#reviewer check PR"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post("/api/command", content=body, headers=headers)

        persistence_port.save_command.assert_called_once()
        saved_cmd = persistence_port.save_command.call_args[0][0]
        assert saved_cmd.target_agent == "reviewer"

    @pytest.mark.asyncio
    async def test_default_agent_routing(self, app, message_port: AsyncMock) -> None:
        body = b'{"text": "do something"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)

        assert resp.status_code == 202
        channel = message_port.publish.call_args[0][0]
        assert channel == "agent:coder"

    @pytest.mark.asyncio
    async def test_auth_rejected_without_signature(self, app) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/command",
                json={"text": "hello"},
            )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_command_id_returned_in_response(self, app, message_port: AsyncMock) -> None:
        body = b'{"text": "#coder hello"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)

        data = resp.json()
        published_cmd = message_port.publish.call_args[0][1]
        assert data["command_id"] == published_cmd.id
        assert data["trace_id"] == published_cmd.trace_id
