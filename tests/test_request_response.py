"""Tests for Request and Response objects."""

import json
import pytest
from zephyr.http.parser import HttpParser
from zephyr.http.request import Request
from zephyr.http.response import Response, JSONResponse, HTMLResponse, RedirectResponse


class TestRequest:
    def _make_request(self, raw: bytes) -> Request:
        parser = HttpParser()
        parsed = parser.feed(raw)
        assert parsed is not None
        return Request.from_parsed(parsed)

    def test_json_body(self) -> None:
        body = b'{"key": "value"}'
        raw = (
            b"POST /api HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"\r\n" + body
        )
        req = self._make_request(raw)
        data = req.json()
        assert data == {"key": "value"}
        # Cached
        assert req.json() is data

    def test_invalid_json(self) -> None:
        body = b"not json"
        raw = (
            b"POST /api HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"\r\n" + body
        )
        req = self._make_request(raw)
        with pytest.raises(ValueError, match="Invalid JSON"):
            req.json()

    def test_cookies(self) -> None:
        raw = (
            b"GET / HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Cookie: session=abc123; theme=dark\r\n"
            b"\r\n"
        )
        req = self._make_request(raw)
        assert req.cookies["session"] == "abc123"
        assert req.cookies["theme"] == "dark"

    def test_query_params(self) -> None:
        raw = b"GET /search?q=hello&limit=10 HTTP/1.1\r\nHost: localhost\r\n\r\n"
        req = self._make_request(raw)
        assert req.query("q") == "hello"
        assert req.query("limit") == "10"
        assert req.query("missing") is None
        assert req.query("missing", "default") == "default"

    def test_form_data(self) -> None:
        body = b"username=admin&password=secret"
        raw = (
            b"POST /login HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Type: application/x-www-form-urlencoded\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"\r\n" + body
        )
        req = self._make_request(raw)
        assert req.form["username"] == ["admin"]
        assert req.form["password"] == ["secret"]

    def test_text_property(self) -> None:
        body = b"Hello, World!"
        raw = (
            b"POST / HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"\r\n" + body
        )
        req = self._make_request(raw)
        assert req.text == "Hello, World!"

    def test_host_property(self) -> None:
        raw = b"GET / HTTP/1.1\r\nHost: example.com\r\n\r\n"
        req = self._make_request(raw)
        assert req.host == "example.com"


class TestResponse:
    def test_basic_response(self) -> None:
        resp = Response("Hello", status_code=200)
        raw = resp.to_bytes()
        assert b"HTTP/1.1 200 OK" in raw
        assert b"Content-Length: 5" in raw
        assert raw.endswith(b"Hello")

    def test_json_response(self) -> None:
        resp = JSONResponse({"key": "value"})
        raw = resp.to_bytes()
        assert b"application/json" in raw
        assert b'"key"' in raw

    def test_html_response(self) -> None:
        resp = HTMLResponse("<h1>Hello</h1>")
        raw = resp.to_bytes()
        assert b"text/html" in raw
        assert b"<h1>Hello</h1>" in raw

    def test_redirect_response(self) -> None:
        resp = RedirectResponse("/new-url", status_code=302)
        raw = resp.to_bytes()
        assert b"302 Found" in raw
        assert b"Location: /new-url" in raw

    def test_set_cookie(self) -> None:
        resp = Response("ok")
        resp.set_cookie("session", "abc123", max_age=3600, httponly=True)
        raw = resp.to_bytes()
        assert b"Set-Cookie:" in raw
        assert b"session=abc123" in raw

    def test_delete_cookie(self) -> None:
        resp = Response("ok")
        resp.delete_cookie("session")
        raw = resp.to_bytes()
        assert b"Max-Age=0" in raw

    def test_custom_headers(self) -> None:
        resp = Response("ok", headers={"X-Custom": "value"})
        raw = resp.to_bytes()
        assert b"X-Custom: value" in raw
