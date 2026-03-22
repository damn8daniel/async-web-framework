"""Tests for middleware system."""

import pytest
from zephyr.http.request import Request
from zephyr.http.response import Response
from zephyr.http.parser import HttpParser
from zephyr.middleware.base import Middleware, MiddlewareChain, NextHandler
from zephyr.middleware.cors import CORSMiddleware


def _make_request(raw: bytes) -> Request:
    parser = HttpParser()
    parsed = parser.feed(raw)
    assert parsed is not None
    return Request.from_parsed(parsed)


class TestMiddlewareChain:
    @pytest.mark.asyncio
    async def test_middleware_order(self) -> None:
        order: list[str] = []

        class MW1(Middleware):
            async def __call__(self, request: Request, call_next: NextHandler) -> Response:
                order.append("mw1_before")
                resp = await call_next(request)
                order.append("mw1_after")
                return resp

        class MW2(Middleware):
            async def __call__(self, request: Request, call_next: NextHandler) -> Response:
                order.append("mw2_before")
                resp = await call_next(request)
                order.append("mw2_after")
                return resp

        chain = MiddlewareChain()
        chain.add(MW1())
        chain.add(MW2())

        async def handler(request: Request) -> Response:
            order.append("handler")
            return Response("ok")

        wrapped = chain.wrap(handler)
        req = _make_request(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        await wrapped(req)

        assert order == [
            "mw1_before", "mw2_before", "handler",
            "mw2_after", "mw1_after",
        ]

    @pytest.mark.asyncio
    async def test_middleware_can_short_circuit(self) -> None:
        class AuthMiddleware(Middleware):
            async def __call__(self, request: Request, call_next: NextHandler) -> Response:
                if "authorization" not in request.headers:
                    return Response("Unauthorized", status_code=401)
                return await call_next(request)

        chain = MiddlewareChain()
        chain.add(AuthMiddleware())

        handler_called = False

        async def handler(request: Request) -> Response:
            nonlocal handler_called
            handler_called = True
            return Response("ok")

        wrapped = chain.wrap(handler)
        req = _make_request(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        resp = await wrapped(req)

        assert resp.status_code == 401
        assert not handler_called

    @pytest.mark.asyncio
    async def test_middleware_can_modify_response(self) -> None:
        class HeaderMiddleware(Middleware):
            async def __call__(self, request: Request, call_next: NextHandler) -> Response:
                resp = await call_next(request)
                resp.headers["X-Powered-By"] = "Zephyr"
                return resp

        chain = MiddlewareChain()
        chain.add(HeaderMiddleware())

        async def handler(request: Request) -> Response:
            return Response("ok")

        wrapped = chain.wrap(handler)
        req = _make_request(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        resp = await wrapped(req)

        assert resp.headers["X-Powered-By"] == "Zephyr"


class TestCORSMiddleware:
    @pytest.mark.asyncio
    async def test_wildcard_origin(self) -> None:
        cors = CORSMiddleware(allow_origins=["*"])
        req = _make_request(
            b"GET / HTTP/1.1\r\nHost: localhost\r\nOrigin: http://example.com\r\n\r\n"
        )

        async def handler(request: Request) -> Response:
            return Response("ok")

        resp = await cors(req, handler)
        assert resp.headers["Access-Control-Allow-Origin"] == "*"

    @pytest.mark.asyncio
    async def test_specific_origin(self) -> None:
        cors = CORSMiddleware(
            allow_origins=["http://example.com"],
            allow_credentials=True,
        )
        req = _make_request(
            b"GET / HTTP/1.1\r\nHost: localhost\r\nOrigin: http://example.com\r\n\r\n"
        )

        async def handler(request: Request) -> Response:
            return Response("ok")

        resp = await cors(req, handler)
        assert resp.headers["Access-Control-Allow-Origin"] == "http://example.com"
        assert resp.headers["Access-Control-Allow-Credentials"] == "true"

    @pytest.mark.asyncio
    async def test_preflight_request(self) -> None:
        cors = CORSMiddleware(
            allow_origins=["*"],
            allow_methods=["GET", "POST"],
            max_age=3600,
        )
        req = _make_request(
            b"OPTIONS /api HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Origin: http://example.com\r\n"
            b"\r\n"
        )

        async def handler(request: Request) -> Response:
            return Response("ok")

        resp = await cors(req, handler)
        assert resp.status_code == 204
        assert "GET" in resp.headers["Access-Control-Allow-Methods"]
        assert resp.headers["Access-Control-Max-Age"] == "3600"

    @pytest.mark.asyncio
    async def test_disallowed_origin(self) -> None:
        cors = CORSMiddleware(
            allow_origins=["http://allowed.com"],
        )
        req = _make_request(
            b"GET / HTTP/1.1\r\nHost: localhost\r\nOrigin: http://evil.com\r\n\r\n"
        )

        async def handler(request: Request) -> Response:
            return Response("ok")

        resp = await cors(req, handler)
        assert "Access-Control-Allow-Origin" not in resp.headers
