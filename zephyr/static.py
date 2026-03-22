"""
Static file serving with MIME type detection.

Serves files from a configured directory with appropriate content types,
cache headers, and protection against directory traversal attacks.
"""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path

from .http.request import Request
from .http.response import Response

# Ensure common types are registered
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")


class StaticFiles:
    """
    Static file handler.

    Serves files from a directory, detecting MIME types and preventing
    path traversal. Intended to be mounted on a route prefix.

    Usage:
        app.mount_static("/static", StaticFiles(directory="./static"))
    """

    __slots__ = ("_directory", "_max_age")

    def __init__(
        self,
        directory: str | Path,
        max_age: int = 3600,
    ) -> None:
        self._directory = Path(directory).resolve()
        self._max_age = max_age

        if not self._directory.is_dir():
            raise ValueError(
                f"Static directory does not exist: {self._directory}"
            )

    async def handle(self, request: Request, file_path: str) -> Response:
        """
        Serve a static file.

        The file_path is the portion of the URL after the mount prefix.
        """
        # Normalize and prevent traversal
        clean_path = os.path.normpath(file_path.lstrip("/"))
        if clean_path.startswith("..") or os.path.isabs(clean_path):
            return Response("Forbidden", status_code=403)

        full_path = self._directory / clean_path

        # Verify resolved path is within the directory
        try:
            full_path = full_path.resolve()
            full_path.relative_to(self._directory)
        except (ValueError, OSError):
            return Response("Forbidden", status_code=403)

        if not full_path.is_file():
            return Response("Not Found", status_code=404)

        # Detect MIME type
        content_type, _ = mimetypes.guess_type(str(full_path))
        if content_type is None:
            content_type = "application/octet-stream"

        # Read and serve
        try:
            content = full_path.read_bytes()
        except PermissionError:
            return Response("Forbidden", status_code=403)

        return Response(
            body=content,
            status_code=200,
            content_type=content_type,
            headers={
                "Cache-Control": f"public, max-age={self._max_age}",
            },
        )
