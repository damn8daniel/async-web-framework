"""
Error handling system.

Provides HTTP exception classes and an exception handler registry
for mapping exceptions to HTTP responses.
"""

from __future__ import annotations

import json
import traceback
from typing import Any, Callable, Awaitable, Type

from .http.request import Request
from .http.response import Response, JSONResponse


class HTTPException(Exception):
    """
    HTTP error that maps directly to a response.

    Raise this from any handler to return an error response:
        raise HTTPException(404, "User not found")
    """

    __slots__ = ("status_code", "detail", "headers")

    def __init__(
        self,
        status_code: int = 500,
        detail: str = "Internal Server Error",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.detail = detail
        self.headers = headers
        super().__init__(detail)


ExceptionHandler = Callable[[Request, Exception], Awaitable[Response]]


class ExceptionHandlerRegistry:
    """
    Registry for exception -> response handlers.

    Allows registering custom handlers for specific exception types.
    Falls back to a default handler that returns JSON error responses.
    """

    __slots__ = ("_handlers", "_debug")

    def __init__(self, debug: bool = False) -> None:
        self._handlers: dict[Type[Exception], ExceptionHandler] = {}
        self._debug = debug

    def add(
        self,
        exc_type: Type[Exception],
        handler: ExceptionHandler,
    ) -> None:
        """Register a handler for an exception type."""
        self._handlers[exc_type] = handler

    async def handle(self, request: Request, exc: Exception) -> Response:
        """
        Handle an exception, returning an appropriate Response.

        Checks registered handlers first (in MRO order), then
        falls back to default handling.
        """
        # Walk the MRO to find the most specific handler
        for cls in type(exc).__mro__:
            if cls in self._handlers:
                return await self._handlers[cls](request, exc)

        # Default handling
        if isinstance(exc, HTTPException):
            return self._http_exception_response(exc)

        return self._default_error_response(exc)

    def _http_exception_response(self, exc: HTTPException) -> Response:
        body = {"error": exc.detail, "status": exc.status_code}
        return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)

    def _default_error_response(self, exc: Exception) -> Response:
        body: dict[str, Any] = {
            "error": "Internal Server Error",
            "status": 500,
        }
        if self._debug:
            body["detail"] = str(exc)
            body["traceback"] = traceback.format_exc()

        return JSONResponse(body, status_code=500)
