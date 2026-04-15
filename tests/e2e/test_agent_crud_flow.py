"""E2E test: Agent CRUD lifecycle via REST API.

Validates add -> list -> remove flow through the full stack
with real SQLitePersistence (not mocked).
"""

import json
import time

import pytest
from httpx import ASGITransport, AsyncClient

from fulcrum.adapters.auth.hmac_auth import compute_signature
from fulcrum.adapters.executor.supervisor import Supervisor
from fulcrum.adapters.interface.websocket_interface import create_app
from fulcrum.adapters.persistence.sqlite_persistence import SQLitePersistence
from fulcrum.ports.message_port import MessagePort
from fulcrum.use_cases.dispatch import DispatchCommand
from fulcrum.use_cases.manage_agents import ManageAgents
from fulcrum.use_cases.observe import ObserveAgents
from fulcrum.use_cases.orchestrate import OrchestrateAgent

_TEST_KEY = b"e2e-agent-crud-key"


def _sign(body: bytes) -> dict[str, str]:
    ts = str(int(time.time()))
    sig = compute_signature(_TEST_KEY, ts, body)
    return {"X-Signature": sig, "X-Timestamp": ts}


@pytest.fixture
async def persistence(tmp_db_path: str):
    p = SQLitePersistence({"path": tmp_db_path})
    await p._ensure_db()
    yield p
    await p.close()


@pytest.fixture
def message_port():
    from unittest.mock import AsyncMock

    port = AsyncMock(spec=MessagePort)
    # subscribe returns a coroutine that never completes (simulates long-running)
    port.subscribe.return_value = None
    return port


@pytest.fixture
def manage_agents(persistence, message_port):
    supervisor = Supervisor()
    observer = ObserveAgents(persistence)
    dispatch = DispatchCommand(message_port, persistence)
    orchestrate = OrchestrateAgent(
        message_port=message_port,
        executor_port=supervisor,
        persistence_port=persistence,
    )
    return ManageAgents(
        persistence=persistence,
        supervisor=supervisor,
        observer=observer,
        message_port=message_port,
        dispatch=dispatch,
        orchestrate=orchestrate,
    )


@pytest.fixture
def app(monkeypatch, message_port, persistence, manage_agents):
    dispatch = DispatchCommand(message_port, persistence)
    monkeypatch.setenv("FULCRUM_HMAC_SECRET", _TEST_KEY.decode())
    return create_app(dispatch, manage_agents)


class TestAgentCRUDFlow:
    """Full agent lifecycle: add -> list -> verify -> remove -> verify gone."""

    @pytest.mark.asyncio
    async def test_full_lifecycle(self, app, manage_agents, persistence) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. List agents — should be empty
            resp = await client.get("/api/agents", headers=_sign(b""))
            assert resp.status_code == 200
            assert resp.json() == []

            # 2. Add agent
            body = json.dumps(
                {
                    "name": "test-agent",
                    "squad": "test-squad",
                    "model": "opus",
                    "worktree": "/tmp/test",
                }
            ).encode()
            headers = _sign(body)
            headers["Content-Type"] = "application/json"
            resp = await client.post("/api/agents", content=body, headers=headers)
            assert resp.status_code == 201
            data = resp.json()
            assert data["name"] == "test-agent"
            assert data["squad"] == "test-squad"
            assert data["model"] == "opus"

            # 3. List agents — should have 1
            resp = await client.get("/api/agents", headers=_sign(b""))
            assert resp.status_code == 200
            agents = resp.json()
            assert len(agents) == 1
            assert agents[0]["name"] == "test-agent"

            # 4. Verify persisted in DB
            found = await persistence.find_agent_config("test-agent")
            assert found is not None
            assert found.squad == "test-squad"

            # 5. Remove agent
            resp = await client.delete(
                "/api/agents/test-agent",
                headers=_sign(b""),
            )
            assert resp.status_code == 200
            assert resp.json()["deleted"] == "test-agent"

            # 6. List agents — should be empty again
            resp = await client.get("/api/agents", headers=_sign(b""))
            assert resp.status_code == 200
            assert resp.json() == []

            # 7. Verify removed from DB
            found = await persistence.find_agent_config("test-agent")
            assert found is None

    @pytest.mark.asyncio
    async def test_add_duplicate_returns_409(self, app, manage_agents) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            body = json.dumps({"name": "dup-agent"}).encode()
            headers = _sign(body)
            headers["Content-Type"] = "application/json"

            # First add succeeds
            resp = await client.post("/api/agents", content=body, headers=headers)
            assert resp.status_code == 201

            # Second add conflicts (supervisor duplicate registration)
            resp = await client.post("/api/agents", content=body, headers=headers)
            assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_remove_nonexistent_returns_404(self, app) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.delete(
                "/api/agents/ghost",
                headers=_sign(b""),
            )
            assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_add_registers_in_supervisor(self, app, manage_agents) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            body = json.dumps({"name": "sup-agent", "squad": "s1"}).encode()
            headers = _sign(body)
            headers["Content-Type"] = "application/json"
            await client.post("/api/agents", content=body, headers=headers)

        # Verify supervisor has the agent registered
        agents = manage_agents._supervisor.list_agents()
        names = [a.name for a in agents]
        assert "sup-agent" in names
