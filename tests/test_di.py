"""Tests for dependency injection."""

import pytest
from zephyr.di.injector import DependencyInjector, Depends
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


class TestDependencyInjector:
    @pytest.mark.asyncio
    async def test_inject_request(self) -> None:
        injector = DependencyInjector()

        async def handler(request: Request) -> Response:
            return Response("ok")

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        assert kwargs["request"] is req

    @pytest.mark.asyncio
    async def test_inject_path_params(self) -> None:
        injector = DependencyInjector()

        async def handler(request: Request, id: int) -> Response:
            return Response("ok")

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {"id": 42})
        assert kwargs["id"] == 42

    @pytest.mark.asyncio
    async def test_depends_sync(self) -> None:
        injector = DependencyInjector()

        def get_db() -> str:
            return "db_connection"

        async def handler(db: str = Depends(get_db)) -> Response:
            return Response(db)

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        assert kwargs["db"] == "db_connection"

    @pytest.mark.asyncio
    async def test_depends_async(self) -> None:
        injector = DependencyInjector()

        async def get_user(request: Request) -> dict:
            return {"name": "Alice"}

        async def handler(user: dict = Depends(get_user)) -> Response:
            return Response("ok")

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        assert kwargs["user"] == {"name": "Alice"}

    @pytest.mark.asyncio
    async def test_depends_caching(self) -> None:
        injector = DependencyInjector()
        call_count = 0

        def get_config() -> dict:
            nonlocal call_count
            call_count += 1
            return {"debug": True}

        async def handler(
            cfg1: dict = Depends(get_config),
            cfg2: dict = Depends(get_config),
        ) -> Response:
            return Response("ok")

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        # Same Depends instance => cached
        assert kwargs["cfg1"] is kwargs["cfg2"]
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_singleton_injection(self) -> None:
        injector = DependencyInjector()

        class Database:
            name = "test_db"

        db = Database()
        injector.register_singleton(Database, db)

        async def handler(request: Request, database: Database) -> Response:
            return Response("ok")

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        assert kwargs["database"] is db

    @pytest.mark.asyncio
    async def test_default_values(self) -> None:
        injector = DependencyInjector()

        async def handler(request: Request, limit: int = 10) -> Response:
            return Response("ok")

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        assert kwargs["limit"] == 10

    @pytest.mark.asyncio
    async def test_nested_depends(self) -> None:
        injector = DependencyInjector()

        def get_config() -> dict:
            return {"db_url": "sqlite://test.db"}

        def get_db(config: dict = Depends(get_config)) -> str:
            return f"connected to {config['db_url']}"

        async def handler(db: str = Depends(get_db)) -> Response:
            return Response(db)

        req = _make_request()
        kwargs = await injector.resolve(handler, req, {})
        assert kwargs["db"] == "connected to sqlite://test.db"
