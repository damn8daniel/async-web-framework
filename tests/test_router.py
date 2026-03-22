"""Tests for the routing system."""

import pytest
from zephyr.http.request import Request
from zephyr.http.response import Response, JSONResponse
from zephyr.routing.router import Router
from zephyr.routing.route import Route, RouteMatch


class TestRoute:
    def test_simple_path(self) -> None:
        async def handler(request: Request) -> Response:
            return Response("ok")

        route = Route(method="GET", path="/hello", handler=handler)
        match = route.match("/hello")
        assert match is not None
        assert match.path_params == {}

    def test_path_params(self) -> None:
        async def handler(request: Request, id: int) -> Response:
            return Response("ok")

        route = Route(method="GET", path="/users/{id:int}", handler=handler)

        match = route.match("/users/42")
        assert match is not None
        assert match.path_params == {"id": 42}

        assert route.match("/users/abc") is None

    def test_multiple_params(self) -> None:
        async def handler(request: Request) -> Response:
            return Response("ok")

        route = Route(
            method="GET",
            path="/users/{user_id:int}/posts/{slug}",
            handler=handler,
        )
        match = route.match("/users/5/posts/hello-world")
        assert match is not None
        assert match.path_params == {"user_id": 5, "slug": "hello-world"}

    def test_no_match(self) -> None:
        async def handler(request: Request) -> Response:
            return Response("ok")

        route = Route(method="GET", path="/hello", handler=handler)
        assert route.match("/goodbye") is None
        assert route.match("/hello/extra") is None

    def test_uuid_param(self) -> None:
        async def handler(request: Request) -> Response:
            return Response("ok")

        route = Route(
            method="GET",
            path="/items/{id:uuid}",
            handler=handler,
        )
        match = route.match("/items/550e8400-e29b-41d4-a716-446655440000")
        assert match is not None
        assert match.path_params["id"] == "550e8400-e29b-41d4-a716-446655440000"

        assert route.match("/items/not-a-uuid") is None


class TestRouter:
    def test_decorator_routing(self) -> None:
        router = Router()

        @router.get("/users")
        async def list_users(request: Request) -> Response:
            return JSONResponse([])

        @router.post("/users")
        async def create_user(request: Request) -> Response:
            return JSONResponse({}, status_code=201)

        match = router.resolve("GET", "/users")
        assert match is not None
        assert match.route.handler is list_users

        match = router.resolve("POST", "/users")
        assert match is not None
        assert match.route.handler is create_user

    def test_method_mismatch(self) -> None:
        router = Router()

        @router.get("/users")
        async def list_users(request: Request) -> Response:
            return JSONResponse([])

        assert router.resolve("POST", "/users") is None

    def test_has_path(self) -> None:
        router = Router()

        @router.get("/users")
        async def get_users(request: Request) -> Response:
            return Response("ok")

        @router.post("/users")
        async def post_users(request: Request) -> Response:
            return Response("ok")

        methods = router.has_path("/users")
        assert "GET" in methods
        assert "POST" in methods

    def test_prefix_router(self) -> None:
        router = Router(prefix="/api/v1")

        @router.get("/users")
        async def list_users(request: Request) -> Response:
            return JSONResponse([])

        match = router.resolve("GET", "/api/v1/users")
        assert match is not None

    def test_include_router(self) -> None:
        main = Router()
        sub = Router(prefix="/api")

        @sub.get("/items")
        async def list_items(request: Request) -> Response:
            return JSONResponse([])

        main.include_router(sub)
        match = main.resolve("GET", "/api/items")
        assert match is not None

    def test_url_for(self) -> None:
        router = Router()

        @router.get("/users/{id:int}", name="get_user")
        async def get_user(request: Request, id: int) -> Response:
            return Response("ok")

        url = router.url_for("get_user", id=42)
        assert url == "/users/42"

    def test_url_for_unknown_name(self) -> None:
        router = Router()
        with pytest.raises(KeyError):
            router.url_for("nonexistent")
