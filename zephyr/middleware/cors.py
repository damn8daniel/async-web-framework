"""
CORS (Cross-Origin Resource Sharing) middleware.

Handles preflight OPTIONS requests and sets appropriate CORS headers
on all responses based on configurable origin, method, and header policies.
"""

from __future__ import annotations

from ..http.request import Request
from ..http.response import Response
from .base import Middleware, NextHandler


class CORSMiddleware(Middleware):
    """
    Configurable CORS middleware.

    Usage:
        app.add_middleware(CORSMiddleware(
            allow_origins=["https://example.com"],
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization"],
            allow_credentials=True,
            max_age=3600,
        ))
    """

    __slots__ = (
        "_allow_origins",
        "_allow_methods",
        "_allow_headers",
        "_expose_headers",
        "_allow_credentials",
        "_max_age",
        "_allow_all_origins",
    )

    def __init__(
        self,
        allow_origins: list[str] | None = None,
        allow_methods: list[str] | None = None,
        allow_headers: list[str] | None = None,
        expose_headers: list[str] | None = None,
        allow_credentials: bool = False,
        max_age: int = 600,
    ) -> None:
        self._allow_origins = allow_origins or ["*"]
        self._allow_methods = allow_methods or [
            "GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"
        ]
        self._allow_headers = allow_headers or ["*"]
        self._expose_headers = expose_headers or []
        self._allow_credentials = allow_credentials
        self._max_age = max_age
        self._allow_all_origins = "*" in self._allow_origins

    async def __call__(
        self, request: Request, call_next: NextHandler
    ) -> Response:
        origin = request.headers.get("origin", "")

        # Handle preflight
        if request.method == "OPTIONS":
            response = Response(status_code=204)
            self._set_cors_headers(response, origin)
            self._set_preflight_headers(response)
            return response

        response = await call_next(request)
        self._set_cors_headers(response, origin)
        return response

    def _set_cors_headers(self, response: Response, origin: str) -> None:
        if self._allow_all_origins and not self._allow_credentials:
            response.headers["Access-Control-Allow-Origin"] = "*"
        elif self._is_allowed_origin(origin):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"

        if self._allow_credentials:
            response.headers["Access-Control-Allow-Credentials"] = "true"

        if self._expose_headers:
            response.headers["Access-Control-Expose-Headers"] = (
                ", ".join(self._expose_headers)
            )

    def _set_preflight_headers(self, response: Response) -> None:
        response.headers["Access-Control-Allow-Methods"] = (
            ", ".join(self._allow_methods)
        )
        response.headers["Access-Control-Allow-Headers"] = (
            ", ".join(self._allow_headers)
        )
        response.headers["Access-Control-Max-Age"] = str(self._max_age)

    def _is_allowed_origin(self, origin: str) -> bool:
        if self._allow_all_origins:
            return True
        return origin in self._allow_origins
