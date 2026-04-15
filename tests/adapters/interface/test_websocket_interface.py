"""Tests for WebSocket + HTTP interface adapter."""

import time
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from fulcrum.adapters.auth.hmac_auth import compute_signature
from fulcrum.adapters.interface.websocket_interface import create_app
from fulcrum.domain.agent import AgentConfig
from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.manage_agents import ManageAgents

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


class TestAgentEndpoints:
    @pytest.fixture
    def manage_agents(self) -> AsyncMock:
        return AsyncMock(spec=ManageAgents)

    @pytest.fixture
    def app_with_agents(
        self, monkeypatch: pytest.MonkeyPatch, dispatch: DispatchCommand, manage_agents: AsyncMock
    ):
        monkeypatch.setenv("FULCRUM_HMAC_SECRET", _TEST_KEY.decode())
        return create_app(dispatch, manage_agents)

    @pytest.mark.asyncio
    async def test_list_agents(self, app_with_agents, manage_agents: AsyncMock) -> None:
        manage_agents.list_agents.return_value = [
            AgentConfig.create(name="alpha", squad="s1"),
        ]
        transport = ASGITransport(app=app_with_agents)
        headers = _sign(b"")
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/agents", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "alpha"

    @pytest.mark.asyncio
    async def test_add_agent(self, app_with_agents, manage_agents: AsyncMock) -> None:
        import json

        body = json.dumps({"name": "beta", "squad": "team-b", "model": "opus"}).encode()
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app_with_agents)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/agents", content=body, headers=headers)
        assert resp.status_code == 201
        manage_agents.add_agent.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_agent_missing_name(self, app_with_agents) -> None:
        body = b'{"squad": "team-b"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app_with_agents)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/agents", content=body, headers=headers)
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_remove_agent(self, app_with_agents, manage_agents: AsyncMock) -> None:
        manage_agents.remove_agent.return_value = True
        headers = _sign(b"")
        transport = ASGITransport(app=app_with_agents)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete("/api/agents/alpha", headers=headers)
        assert resp.status_code == 200
        manage_agents.remove_agent.assert_called_once_with("alpha")

    @pytest.mark.asyncio
    async def test_remove_nonexistent_agent(
        self, app_with_agents, manage_agents: AsyncMock
    ) -> None:
        manage_agents.remove_agent.return_value = False
        headers = _sign(b"")
        transport = ASGITransport(app=app_with_agents)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete("/api/agents/ghost", headers=headers)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_no_manage_agents_returns_501(
        self, monkeypatch: pytest.MonkeyPatch, dispatch: DispatchCommand
    ) -> None:
        monkeypatch.setenv("FULCRUM_HMAC_SECRET", _TEST_KEY.decode())
        app = create_app(dispatch)  # no manage_agents
        headers = _sign(b"")
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/agents", headers=headers)
        assert resp.status_code == 501
