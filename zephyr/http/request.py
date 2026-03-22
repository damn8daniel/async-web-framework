"""
HTTP Request object.

Wraps parsed HTTP data into a developer-friendly interface with
lazy JSON parsing, cookie extraction, and header access.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs

from .parser import ParsedRequest


@dataclass(slots=True)
class Request:
    """Immutable HTTP request object exposed to route handlers."""

    method: str
    path: str
    version: str
    headers: dict[str, str]
    raw_headers: list[tuple[str, str]]
    query_params: dict[str, list[str]]
    body: bytes
    path_params: dict[str, str] = field(default_factory=dict)
    state: dict[str, Any] = field(default_factory=dict)

    _json_cache: Any = field(default=None, repr=False)
    _cookies_cache: dict[str, str] | None = field(default=None, repr=False)
    _form_cache: dict[str, list[str]] | None = field(default=None, repr=False)

    @classmethod
    def from_parsed(cls, parsed: ParsedRequest) -> Request:
        return cls(
            method=parsed.method,
            path=parsed.path,
            version=parsed.version,
            headers=parsed.headers,
            raw_headers=parsed.raw_headers,
            query_params=parsed.query_params,
            body=parsed.body,
        )

    @property
    def content_type(self) -> str | None:
        return self.headers.get("content-type")

    @property
    def content_length(self) -> int:
        try:
            return int(self.headers.get("content-length", "0"))
        except ValueError:
            return 0

    @property
    def host(self) -> str | None:
        return self.headers.get("host")

    def json(self) -> Any:
        """Parse body as JSON. Cached after first call."""
        if self._json_cache is None:
            try:
                self._json_cache = json.loads(self.body)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ValueError(f"Invalid JSON body: {exc}") from exc
        return self._json_cache

    @property
    def text(self) -> str:
        """Decode body as UTF-8 text."""
        return self.body.decode("utf-8", errors="replace")

    @property
    def cookies(self) -> dict[str, str]:
        """Parse Cookie header into a dict."""
        if self._cookies_cache is None:
            self._cookies_cache = {}
            cookie_header = self.headers.get("cookie", "")
            if cookie_header:
                for pair in cookie_header.split(";"):
                    pair = pair.strip()
                    if "=" in pair:
                        name, _, value = pair.partition("=")
                        self._cookies_cache[name.strip()] = value.strip()
        return self._cookies_cache

    @property
    def form(self) -> dict[str, list[str]]:
        """Parse URL-encoded form body."""
        if self._form_cache is None:
            ct = self.content_type or ""
            if "application/x-www-form-urlencoded" in ct:
                self._form_cache = parse_qs(self.body.decode("utf-8"))
            else:
                self._form_cache = {}
        return self._form_cache

    def query(self, name: str, default: str | None = None) -> str | None:
        """Get a single query parameter value."""
        values = self.query_params.get(name)
        if values:
            return values[0]
        return default
