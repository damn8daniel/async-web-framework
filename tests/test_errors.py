"""Tests for error handling."""

import pytest
from zephyr.errors import HTTPException, ExceptionHandlerRegistry
from zephyr.http.request import Request
from zephyr.http.response import Response


def _make_request() -> Request:
    return Request(
        method="GET",
        path="/test",
        version="HTTP/1.1",
        headers={},
        raw_headers=[],
        query_params={},
        body=b"",
    )


class TestHTTPException:
    def test_basic(self) -> None:
        exc = HTTPException(404, "Not Found")
        assert exc.status_code == 404
        assert exc.detail == "Not Found"
        assert str(exc) == "Not Found"

    def test_with_headers(self) -> None:
        exc = HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
        assert exc.headers["WWW-Authenticate"] == "Bearer"


class TestExceptionHandlerRegistry:
    @pytest.mark.asyncio
    async def test_http_exception_default(self) -> None:
        registry = ExceptionHandlerRegistry()
        req = _make_request()
        exc = HTTPException(404, "Not Found")
        resp = await registry.handle(req, exc)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_unhandled_exception_default(self) -> None:
        registry = ExceptionHandlerRegistry()
        req = _make_request()
        resp = await registry.handle(req, ValueError("boom"))
        assert resp.status_code == 500

    @pytest.mark.asyncio
    async def test_debug_mode(self) -> None:
        registry = ExceptionHandlerRegistry(debug=True)
        req = _make_request()
        resp = await registry.handle(req, ValueError("detailed error"))
        assert resp.status_code == 500
        assert b"detailed error" in resp.body

    @pytest.mark.asyncio
    async def test_custom_handler(self) -> None:
        registry = ExceptionHandlerRegistry()

        async def handle_value_error(request: Request, exc: Exception) -> Response:
            return Response(f"Custom: {exc}", status_code=422)

        registry.add(ValueError, handle_value_error)
        req = _make_request()
        resp = await registry.handle(req, ValueError("bad input"))
        assert resp.status_code == 422
        assert resp.body == b"Custom: bad input"

    @pytest.mark.asyncio
    async def test_handler_mro_lookup(self) -> None:
        """Custom handler for base class catches subclass exceptions."""
        registry = ExceptionHandlerRegistry()

        async def handle_any(request: Request, exc: Exception) -> Response:
            return Response("caught", status_code=418)

        registry.add(Exception, handle_any)
        req = _make_request()
        resp = await registry.handle(req, TypeError("nope"))
        assert resp.status_code == 418
