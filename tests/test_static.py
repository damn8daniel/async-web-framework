"""Tests for static file serving."""

import os
import tempfile
import pytest
from zephyr.http.request import Request
from zephyr.static import StaticFiles


def _make_request(path: str) -> Request:
    return Request(
        method="GET",
        path=path,
        version="HTTP/1.1",
        headers={},
        raw_headers=[],
        query_params={},
        body=b"",
    )


class TestStaticFiles:
    def test_invalid_directory(self) -> None:
        with pytest.raises(ValueError, match="does not exist"):
            StaticFiles(directory="/nonexistent/path")

    @pytest.mark.asyncio
    async def test_serve_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "test.txt")
            with open(filepath, "w") as f:
                f.write("hello")

            static = StaticFiles(directory=tmpdir)
            req = _make_request("/static/test.txt")
            resp = await static.handle(req, "/test.txt")

            assert resp.status_code == 200
            assert resp.body == b"hello"
            assert "text/plain" in resp.headers["Content-Type"]

    @pytest.mark.asyncio
    async def test_serve_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "index.html")
            with open(filepath, "w") as f:
                f.write("<h1>Hello</h1>")

            static = StaticFiles(directory=tmpdir)
            resp = await static.handle(_make_request("/"), "/index.html")

            assert resp.status_code == 200
            assert "text/html" in resp.headers["Content-Type"]

    @pytest.mark.asyncio
    async def test_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            static = StaticFiles(directory=tmpdir)
            resp = await static.handle(_make_request("/"), "/missing.txt")
            assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_directory_traversal_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            static = StaticFiles(directory=tmpdir)
            resp = await static.handle(_make_request("/"), "/../../../etc/passwd")
            assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_cache_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            filepath = os.path.join(tmpdir, "style.css")
            with open(filepath, "w") as f:
                f.write("body {}")

            static = StaticFiles(directory=tmpdir, max_age=7200)
            resp = await static.handle(_make_request("/"), "/style.css")

            assert resp.status_code == 200
            assert "max-age=7200" in resp.headers["Cache-Control"]
