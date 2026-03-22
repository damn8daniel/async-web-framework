"""Tests for session middleware."""

import pytest
from zephyr.http.parser import HttpParser
from zephyr.http.request import Request
from zephyr.http.response import Response
from zephyr.middleware.session import SessionMiddleware


def _make_request(cookie: str = "") -> Request:
    headers = "Host: localhost\r\n"
    if cookie:
        headers += f"Cookie: {cookie}\r\n"
    raw = f"GET / HTTP/1.1\r\n{headers}\r\n".encode()
    parser = HttpParser()
    parsed = parser.feed(raw)
    assert parsed is not None
    return Request.from_parsed(parsed)


class TestSessionMiddleware:
    @pytest.mark.asyncio
    async def test_empty_session(self) -> None:
        mw = SessionMiddleware(secret_key="test-secret")
        req = _make_request()

        async def handler(request: Request) -> Response:
            assert request.state["session"] == {}
            return Response("ok")

        resp = await mw(req, handler)
        assert "Set-Cookie" in resp.to_bytes().decode("latin-1")

    @pytest.mark.asyncio
    async def test_session_roundtrip(self) -> None:
        mw = SessionMiddleware(secret_key="test-secret")

        # First request: set session data
        req1 = _make_request()

        async def handler1(request: Request) -> Response:
            request.state["session"]["user"] = "alice"
            return Response("ok")

        resp1 = await mw(req1, handler1)

        # Extract the cookie from the response
        raw_resp = resp1.to_bytes().decode("latin-1")
        cookie_line = [
            line for line in raw_resp.split("\r\n")
            if line.startswith("Set-Cookie: zephyr_session=")
        ][0]
        cookie_value = cookie_line.split("=", 1)[1].split(";")[0].strip('"')

        # Second request: verify session data persists
        req2 = _make_request(f"zephyr_session={cookie_value}")

        async def handler2(request: Request) -> Response:
            assert request.state["session"]["user"] == "alice"
            return Response("ok")

        await mw(req2, handler2)

    @pytest.mark.asyncio
    async def test_tampered_session(self) -> None:
        mw = SessionMiddleware(secret_key="test-secret")
        req = _make_request("zephyr_session=tampered.invalidsig")

        async def handler(request: Request) -> Response:
            # Tampered session should be empty
            assert request.state["session"] == {}
            return Response("ok")

        await mw(req, handler)
