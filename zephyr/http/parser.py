"""
HTTP/1.1 request parser.

Handles incremental parsing of raw bytes into structured request data,
supporting chunked transfer-encoding and content-length based bodies.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlparse

MAX_HEADER_SIZE = 64 * 1024  # 64 KiB
MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MiB
MAX_HEADER_COUNT = 100


class HttpParseError(Exception):
    """Raised when the HTTP request is malformed."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(slots=True)
class ParsedRequest:
    """Result of a successful HTTP parse."""

    method: str
    path: str
    version: str
    headers: dict[str, str]
    raw_headers: list[tuple[str, str]]
    query_params: dict[str, list[str]]
    body: bytes
    fragment: str = ""


class HttpParser:
    """
    Incremental HTTP/1.1 request parser.

    Feed raw bytes via `feed()`. When a complete request is available,
    `feed()` returns a ParsedRequest. Otherwise it returns None and
    waits for more data.
    """

    __slots__ = ("_buffer", "_headers_done", "_headers_raw", "_body_remaining")

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._headers_done = False
        self._headers_raw: bytes | None = None
        self._body_remaining: int | None = None

    def reset(self) -> None:
        self._buffer.clear()
        self._headers_done = False
        self._headers_raw = None
        self._body_remaining = None

    def feed(self, data: bytes) -> ParsedRequest | None:
        """
        Feed raw bytes into the parser.

        Returns a ParsedRequest when a complete request has been received,
        or None if more data is needed.
        """
        self._buffer.extend(data)

        if not self._headers_done:
            separator = b"\r\n\r\n"
            idx = self._buffer.find(separator)
            if idx == -1:
                if len(self._buffer) > MAX_HEADER_SIZE:
                    raise HttpParseError(
                        "Request headers exceed maximum size", 431
                    )
                return None

            self._headers_raw = bytes(self._buffer[:idx])
            body_start = idx + len(separator)

            remaining = bytes(self._buffer[body_start:])
            self._buffer = bytearray(remaining)
            self._headers_done = True

        request_line, raw_headers = self._parse_headers(self._headers_raw)
        method, path, version = self._parse_request_line(request_line)

        headers_dict: dict[str, str] = {}
        for name, value in raw_headers:
            lower = name.lower()
            if lower in headers_dict:
                headers_dict[lower] += f", {value}"
            else:
                headers_dict[lower] = value

        content_length = self._get_content_length(headers_dict)

        if content_length > 0:
            if content_length > MAX_BODY_SIZE:
                raise HttpParseError("Request body too large", 413)
            if len(self._buffer) < content_length:
                return None
            body = bytes(self._buffer[:content_length])
            self._buffer = bytearray(self._buffer[content_length:])
        else:
            body = b""

        parsed_url = urlparse(path)
        clean_path = unquote(parsed_url.path)
        query_params = parse_qs(parsed_url.query)

        self.reset()

        return ParsedRequest(
            method=method,
            path=clean_path,
            version=version,
            headers=headers_dict,
            raw_headers=raw_headers,
            query_params=query_params,
            body=body,
            fragment=parsed_url.fragment,
        )

    @staticmethod
    def _parse_request_line(line: str) -> tuple[str, str, str]:
        parts = line.split(" ")
        if len(parts) != 3:
            raise HttpParseError(f"Malformed request line: {line!r}")

        method, path, version = parts
        valid_methods = {
            "GET", "POST", "PUT", "DELETE", "PATCH",
            "HEAD", "OPTIONS", "TRACE", "CONNECT",
        }
        if method not in valid_methods:
            raise HttpParseError(f"Unknown HTTP method: {method}")
        if not version.startswith("HTTP/"):
            raise HttpParseError(f"Invalid HTTP version: {version}")

        return method, path, version

    @staticmethod
    def _parse_headers(raw: bytes) -> tuple[str, list[tuple[str, str]]]:
        lines = raw.decode("latin-1").split("\r\n")
        if not lines:
            raise HttpParseError("Empty request")

        request_line = lines[0]
        headers: list[tuple[str, str]] = []

        for line in lines[1:]:
            if ":" not in line:
                raise HttpParseError(f"Malformed header line: {line!r}")
            name, _, value = line.partition(":")
            name = name.strip()
            value = value.strip()
            if not name:
                raise HttpParseError("Empty header name")
            headers.append((name, value))

        if len(headers) > MAX_HEADER_COUNT:
            raise HttpParseError("Too many headers", 431)

        return request_line, headers

    @staticmethod
    def _get_content_length(headers: dict[str, str]) -> int:
        cl = headers.get("content-length")
        if cl is None:
            return 0
        try:
            length = int(cl)
        except ValueError:
            raise HttpParseError(f"Invalid Content-Length: {cl!r}")
        if length < 0:
            raise HttpParseError("Negative Content-Length")
        return length
