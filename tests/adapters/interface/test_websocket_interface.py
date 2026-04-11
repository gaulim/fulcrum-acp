"""Tests for WebSocket + HTTP interface adapter."""

import time
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from fulcrum.adapters.auth.hmac_auth import compute_signature
from fulcrum.adapters.interface.websocket_interface import create_app
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand

_TEST_KEY = b"test-signing-key-for-unit-tests"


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


class TestHTTPEndpoints:
    @pytest.mark.asyncio
    async def test_health(self, app) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_post_command_success(self, app) -> None:
        body = b'{"text": "#coder fix the bug"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 202
        data = resp.json()
        assert "command_id" in data
        assert "trace_id" in data

    @pytest.mark.asyncio
    async def test_post_command_missing_text(self, app) -> None:
        body = b'{"foo": "bar"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_post_command_empty_text(self, app) -> None:
        body = b'{"text": "   "}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 400
