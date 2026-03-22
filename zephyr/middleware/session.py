"""
Cookie-based session middleware with HMAC signing.

Sessions are stored client-side as signed JSON cookies. The signature
prevents tampering — any modification invalidates the session.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from ..http.request import Request
from ..http.response import Response
from .base import Middleware, NextHandler

SESSION_STATE_KEY = "session"


class SessionMiddleware(Middleware):
    """
    Signed cookie session middleware.

    The session data is JSON-serialized, base64-encoded, and HMAC-signed.
    Format: base64(json_data).signature

    Usage:
        app.add_middleware(SessionMiddleware(secret_key="your-secret"))
    """

    __slots__ = (
        "_secret", "_cookie_name", "_max_age", "_path",
        "_httponly", "_secure", "_samesite",
    )

    def __init__(
        self,
        secret_key: str,
        cookie_name: str = "zephyr_session",
        max_age: int = 86400,  # 24 hours
        path: str = "/",
        httponly: bool = True,
        secure: bool = False,
        samesite: str = "Lax",
    ) -> None:
        self._secret = secret_key.encode("utf-8")
        self._cookie_name = cookie_name
        self._max_age = max_age
        self._path = path
        self._httponly = httponly
        self._secure = secure
        self._samesite = samesite

    async def __call__(
        self, request: Request, call_next: NextHandler
    ) -> Response:
        session_data = self._load_session(request)
        request.state[SESSION_STATE_KEY] = session_data

        response = await call_next(request)

        # Persist session back to cookie
        updated = request.state.get(SESSION_STATE_KEY, {})
        self._save_session(response, updated)
        return response

    def _load_session(self, request: Request) -> dict[str, Any]:
        """Decode and verify the session cookie."""
        raw = request.cookies.get(self._cookie_name)
        if not raw:
            return {}

        try:
            parts = raw.rsplit(".", 1)
            if len(parts) != 2:
                return {}

            payload_b64, signature = parts
            expected_sig = self._sign(payload_b64)

            if not hmac.compare_digest(signature, expected_sig):
                return {}

            payload_bytes = base64.urlsafe_b64decode(
                payload_b64.encode("utf-8")
            )
            data = json.loads(payload_bytes)

            # Check expiration
            if "_exp" in data and data["_exp"] < time.time():
                return {}

            return data
        except Exception:
            return {}

    def _save_session(
        self, response: Response, data: dict[str, Any]
    ) -> None:
        """Serialize, sign, and set the session cookie."""
        data["_exp"] = time.time() + self._max_age

        payload = json.dumps(data, separators=(",", ":")).encode("utf-8")
        payload_b64 = base64.urlsafe_b64encode(payload).decode("utf-8")
        signature = self._sign(payload_b64)
        cookie_value = f"{payload_b64}.{signature}"

        response.set_cookie(
            name=self._cookie_name,
            value=cookie_value,
            max_age=self._max_age,
            path=self._path,
            httponly=self._httponly,
            secure=self._secure,
            samesite=self._samesite,
        )

    def _sign(self, payload: str) -> str:
        """Create HMAC-SHA256 signature."""
        return hmac.new(
            self._secret,
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
