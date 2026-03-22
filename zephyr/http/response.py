"""
HTTP Response objects.

Provides a base Response class and convenience subclasses for JSON,
HTML, and redirect responses. Handles serialization to raw HTTP bytes.
"""

from __future__ import annotations

import json
from http.cookies import SimpleCookie
from typing import Any

from .status import HTTP_STATUS_PHRASES


class Response:
    """
    HTTP response object.

    Build a response with status, headers, and body. Call `to_bytes()`
    to serialize into a raw HTTP/1.1 response.
    """

    __slots__ = ("status_code", "headers", "body", "_cookies")

    def __init__(
        self,
        body: bytes | str = b"",
        status_code: int = 200,
        content_type: str = "text/plain; charset=utf-8",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.headers: dict[str, str] = headers or {}
        self._cookies: SimpleCookie = SimpleCookie()

        if isinstance(body, str):
            self.body = body.encode("utf-8")
        else:
            self.body = body

        if "content-type" not in {k.lower() for k in self.headers}:
            self.headers["Content-Type"] = content_type

    def set_cookie(
        self,
        name: str,
        value: str,
        max_age: int | None = None,
        path: str = "/",
        domain: str | None = None,
        secure: bool = False,
        httponly: bool = True,
        samesite: str = "Lax",
    ) -> None:
        """Set a cookie on the response."""
        self._cookies[name] = value
        morsel = self._cookies[name]
        morsel["path"] = path
        morsel["samesite"] = samesite
        if max_age is not None:
            morsel["max-age"] = str(max_age)
        if domain:
            morsel["domain"] = domain
        if secure:
            morsel["secure"] = True
        if httponly:
            morsel["httponly"] = True

    def delete_cookie(self, name: str, path: str = "/") -> None:
        """Delete a cookie by setting max-age to 0."""
        self.set_cookie(name, "", max_age=0, path=path)

    def to_bytes(self) -> bytes:
        """Serialize the response to raw HTTP/1.1 bytes."""
        reason = HTTP_STATUS_PHRASES.get(self.status_code, "Unknown")
        lines: list[str] = [f"HTTP/1.1 {self.status_code} {reason}"]

        final_headers = dict(self.headers)
        final_headers["Content-Length"] = str(len(self.body))

        if "connection" not in {k.lower() for k in final_headers}:
            final_headers["Connection"] = "close"

        for key, value in final_headers.items():
            lines.append(f"{key}: {value}")

        for morsel in self._cookies.values():
            lines.append(f"Set-Cookie: {morsel.OutputString()}")

        header_block = "\r\n".join(lines) + "\r\n\r\n"
        return header_block.encode("latin-1") + self.body


class JSONResponse(Response):
    """JSON response with automatic serialization."""

    def __init__(
        self,
        data: Any,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(data, ensure_ascii=False, default=str)
        super().__init__(
            body=body.encode("utf-8"),
            status_code=status_code,
            content_type="application/json; charset=utf-8",
            headers=headers,
        )


class HTMLResponse(Response):
    """HTML response."""

    def __init__(
        self,
        html: str,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            body=html.encode("utf-8"),
            status_code=status_code,
            content_type="text/html; charset=utf-8",
            headers=headers,
        )


class RedirectResponse(Response):
    """HTTP redirect response."""

    def __init__(
        self,
        url: str,
        status_code: int = 307,
        headers: dict[str, str] | None = None,
    ) -> None:
        hdrs = headers or {}
        hdrs["Location"] = url
        super().__init__(
            body=b"",
            status_code=status_code,
            headers=hdrs,
        )
