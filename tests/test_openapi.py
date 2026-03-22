"""Tests for OpenAPI spec generation."""

import pytest
from zephyr.http.request import Request
from zephyr.http.response import Response, JSONResponse
from zephyr.openapi import OpenAPIGenerator
from zephyr.routing.router import Router


class TestOpenAPIGenerator:
    def test_basic_spec(self) -> None:
        router = Router()

        @router.get("/users", summary="List users", tags=["users"])
        async def list_users(request: Request) -> Response:
            return JSONResponse([])

        gen = OpenAPIGenerator(
            title="Test API",
            version="1.0.0",
            routes=router.routes,
        )
        spec = gen.generate()

        assert spec["openapi"] == "3.1.0"
        assert spec["info"]["title"] == "Test API"
        assert spec["info"]["version"] == "1.0.0"
        assert "/users" in spec["paths"]
        assert "get" in spec["paths"]["/users"]
        assert spec["paths"]["/users"]["get"]["summary"] == "List users"
        assert spec["paths"]["/users"]["get"]["tags"] == ["users"]

    def test_path_parameters(self) -> None:
        router = Router()

        @router.get("/users/{id:int}")
        async def get_user(request: Request, id: int) -> Response:
            return JSONResponse({})

        gen = OpenAPIGenerator(routes=router.routes)
        spec = gen.generate()

        path_item = spec["paths"]["/users/{id}"]
        params = path_item["get"]["parameters"]
        path_params = [p for p in params if p["in"] == "path"]
        assert len(path_params) == 1
        assert path_params[0]["name"] == "id"
        assert path_params[0]["schema"]["type"] == "integer"
        assert path_params[0]["required"] is True

    def test_multiple_methods(self) -> None:
        router = Router()

        @router.get("/items")
        async def list_items(request: Request) -> Response:
            return JSONResponse([])

        @router.post("/items")
        async def create_item(request: Request) -> Response:
            return JSONResponse({})

        gen = OpenAPIGenerator(routes=router.routes)
        spec = gen.generate()

        assert "get" in spec["paths"]["/items"]
        assert "post" in spec["paths"]["/items"]

    def test_json_output(self) -> None:
        gen = OpenAPIGenerator(title="Test", version="0.1.0", routes=[])
        json_str = gen.generate_json()
        assert '"openapi": "3.1.0"' in json_str
        assert '"title": "Test"' in json_str

    def test_operation_id(self) -> None:
        router = Router()

        @router.get("/health", name="health_check")
        async def health(request: Request) -> Response:
            return JSONResponse({"status": "ok"})

        gen = OpenAPIGenerator(routes=router.routes)
        spec = gen.generate()

        assert spec["paths"]["/health"]["get"]["operationId"] == "health_check"
