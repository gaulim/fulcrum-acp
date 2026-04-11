"""HMAC-SHA256 authentication middleware for FastAPI."""

import hashlib
import hmac
import logging
import os
import time

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger(__name__)

# Requests older than this many seconds are rejected
MAX_TIMESTAMP_DRIFT = 300  # 5 minutes

# Environment variable holding the shared signing key
_SIGNING_KEY_ENV = "FULCRUM_HMAC_SECRET"


def _load_signing_key() -> bytes:
    """Load the HMAC signing key from the environment."""
    value = os.environ.get(_SIGNING_KEY_ENV)
    if not value:
        logger.warning("%s is not set — requests will be rejected", _SIGNING_KEY_ENV)
        return b""
    return value.encode()


class HMACAuthMiddleware(BaseHTTPMiddleware):
    """Validate HMAC-SHA256 signatures on incoming requests.

    Expected headers:
      X-Signature: hex-encoded HMAC(key, timestamp + body)
      X-Timestamp: unix epoch seconds (string)

    The signing key is read from ${FULCRUM_HMAC_SECRET}.
    Health-check endpoints (GET /api/health) are exempt.
    """

    EXEMPT_PATHS = frozenset({"/api/health"})

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self._key = _load_signing_key()

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        """Verify HMAC signature before forwarding to the route handler."""
        # Skip auth for exempt paths
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)

        # Skip auth for WebSocket upgrades (handled at connect time)
        if request.headers.get("upgrade", "").lower() == "websocket":
            return await call_next(request)

        signature = request.headers.get("X-Signature")
        timestamp = request.headers.get("X-Timestamp")

        if not signature or not timestamp:
            return JSONResponse(
                status_code=401,
                content={"detail": "missing X-Signature or X-Timestamp header"},
            )

        # Reject stale requests
        try:
            ts = int(timestamp)
        except ValueError:
            return JSONResponse(status_code=401, content={"detail": "invalid timestamp"})

        if abs(time.time() - ts) > MAX_TIMESTAMP_DRIFT:
            return JSONResponse(status_code=401, content={"detail": "timestamp drift too large"})

        # Read body and verify
        body = await request.body()
        expected = compute_signature(self._key, timestamp, body)

        if not hmac.compare_digest(signature, expected):
            logger.warning("HMAC verification failed path=%s", request.url.path)
            return JSONResponse(status_code=403, content={"detail": "invalid signature"})

        return await call_next(request)


def compute_signature(key: bytes, timestamp: str, body: bytes) -> str:
    """Compute HMAC-SHA256 signature for the given payload.

    Args:
        key: The shared signing key.
        timestamp: Unix epoch seconds as a string.
        body: The raw request body bytes.

    Returns:
        Hex-encoded HMAC-SHA256 digest.
    """
    message = timestamp.encode() + body
    return hmac.new(key, message, hashlib.sha256).hexdigest()
