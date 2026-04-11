"""Tests for HMAC-SHA256 authentication middleware."""

import time

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from fulcrum.adapters.auth.hmac_auth import HMACAuthMiddleware, compute_signature

_TEST_KEY = b"test-signing-key-for-unit-tests"


def _make_app() -> FastAPI:
    """Create a minimal FastAPI app with HMAC middleware for testing."""
    app = FastAPI()
    app.add_middleware(HMACAuthMiddleware)

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post("/api/command")
    async def command(payload: dict) -> JSONResponse:
        return JSONResponse(content={"ok": True})

    return app


def _sign(body: bytes, ts: str | None = None) -> dict[str, str]:
    """Build signed headers for a request."""
    ts = ts or str(int(time.time()))
    sig = compute_signature(_TEST_KEY, ts, body)
    return {"X-Signature": sig, "X-Timestamp": ts}


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    monkeypatch.setenv("FULCRUM_HMAC_SECRET", _TEST_KEY.decode())
    return _make_app()


class TestHMACAuth:
    @pytest.mark.asyncio
    async def test_health_endpoint_exempt(self, app: FastAPI) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_missing_headers_returns_401(self, app: FastAPI) -> None:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", json={"text": "hi"})
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_valid_signature_passes(self, app: FastAPI) -> None:
        body = b'{"text": "hello"}'
        headers = _sign(body)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_invalid_signature_returns_403(self, app: FastAPI) -> None:
        body = b'{"text": "hello"}'
        headers = _sign(body)
        headers["X-Signature"] = "0" * 64  # wrong signature
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_stale_timestamp_returns_401(self, app: FastAPI) -> None:
        body = b'{"text": "hello"}'
        old_ts = str(int(time.time()) - 600)  # 10 minutes ago
        headers = _sign(body, ts=old_ts)
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_timestamp_returns_401(self, app: FastAPI) -> None:
        body = b'{"text": "hello"}'
        headers = {"X-Signature": "abc", "X-Timestamp": "not-a-number"}
        headers["Content-Type"] = "application/json"
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/api/command", content=body, headers=headers)
        assert resp.status_code == 401


class TestComputeSignature:
    def test_deterministic(self) -> None:
        sig1 = compute_signature(b"key", "12345", b"body")
        sig2 = compute_signature(b"key", "12345", b"body")
        assert sig1 == sig2

    def test_different_keys_produce_different_signatures(self) -> None:
        sig1 = compute_signature(b"key1", "12345", b"body")
        sig2 = compute_signature(b"key2", "12345", b"body")
        assert sig1 != sig2
