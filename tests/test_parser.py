"""Tests for the HTTP/1.1 parser."""

import pytest
from zephyr.http.parser import HttpParser, HttpParseError


class TestHttpParser:
    def setup_method(self) -> None:
        self.parser = HttpParser()

    def test_parse_simple_get(self) -> None:
        raw = b"GET /hello HTTP/1.1\r\nHost: localhost\r\n\r\n"
        result = self.parser.feed(raw)
        assert result is not None
        assert result.method == "GET"
        assert result.path == "/hello"
        assert result.version == "HTTP/1.1"
        assert result.headers["host"] == "localhost"

    def test_parse_with_query_params(self) -> None:
        raw = b"GET /search?q=python&page=2 HTTP/1.1\r\nHost: localhost\r\n\r\n"
        result = self.parser.feed(raw)
        assert result is not None
        assert result.path == "/search"
        assert result.query_params["q"] == ["python"]
        assert result.query_params["page"] == ["2"]

    def test_parse_post_with_body(self) -> None:
        body = b'{"name":"test"}'
        raw = (
            b"POST /api/users HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"\r\n" + body
        )
        result = self.parser.feed(raw)
        assert result is not None
        assert result.method == "POST"
        assert result.body == body
        assert result.headers["content-type"] == "application/json"

    def test_incremental_feed(self) -> None:
        part1 = b"GET /hello HTT"
        part2 = b"P/1.1\r\nHost: localhost\r\n\r\n"
        assert self.parser.feed(part1) is None
        result = self.parser.feed(part2)
        assert result is not None
        assert result.method == "GET"

    def test_malformed_request_line(self) -> None:
        with pytest.raises(HttpParseError):
            self.parser.feed(b"INVALID\r\n\r\n")

    def test_unknown_method(self) -> None:
        with pytest.raises(HttpParseError, match="Unknown HTTP method"):
            self.parser.feed(b"FOOBAR /path HTTP/1.1\r\nHost: x\r\n\r\n")

    def test_multiple_headers_same_name(self) -> None:
        raw = (
            b"GET / HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Accept: text/html\r\n"
            b"Accept: application/json\r\n"
            b"\r\n"
        )
        result = self.parser.feed(raw)
        assert result is not None
        assert "text/html" in result.headers["accept"]
        assert "application/json" in result.headers["accept"]

    def test_url_decoding(self) -> None:
        raw = b"GET /hello%20world HTTP/1.1\r\nHost: localhost\r\n\r\n"
        result = self.parser.feed(raw)
        assert result is not None
        assert result.path == "/hello world"

    def test_empty_body_for_get(self) -> None:
        raw = b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"
        result = self.parser.feed(raw)
        assert result is not None
        assert result.body == b""

    def test_negative_content_length(self) -> None:
        raw = (
            b"POST / HTTP/1.1\r\n"
            b"Host: localhost\r\n"
            b"Content-Length: -1\r\n"
            b"\r\n"
        )
        with pytest.raises(HttpParseError, match="Negative"):
            self.parser.feed(raw)
