"""
OpenAPI 3.1 specification generator.

Automatically generates an OpenAPI spec from registered routes,
inspecting handler signatures, type hints, and docstrings.
"""

from __future__ import annotations

import inspect
import json
from typing import Any, get_type_hints

from .http.response import JSONResponse, Response
from .routing.route import Route, TYPE_CONVERTERS


# Python type -> OpenAPI schema type mapping
_TYPE_MAP: dict[type, dict[str, str]] = {
    str: {"type": "string"},
    int: {"type": "integer"},
    float: {"type": "number"},
    bool: {"type": "boolean"},
    list: {"type": "array"},
    dict: {"type": "object"},
}


class OpenAPIGenerator:
    """
    Generates OpenAPI 3.1 specification from routes.

    Usage:
        generator = OpenAPIGenerator(
            title="My API",
            version="1.0.0",
            routes=app.router.routes,
        )
        spec = generator.generate()
    """

    __slots__ = (
        "_title", "_version", "_description", "_routes",
        "_servers", "_contact", "_license",
    )

    def __init__(
        self,
        title: str = "Zephyr API",
        version: str = "1.0.0",
        description: str = "",
        routes: list[Route] | None = None,
        servers: list[dict[str, str]] | None = None,
    ) -> None:
        self._title = title
        self._version = version
        self._description = description
        self._routes = routes or []
        self._servers = servers or [{"url": "/"}]

    def generate(self) -> dict[str, Any]:
        """Generate the full OpenAPI specification as a dict."""
        spec: dict[str, Any] = {
            "openapi": "3.1.0",
            "info": {
                "title": self._title,
                "version": self._version,
            },
            "paths": {},
            "components": {"schemas": {}},
        }

        if self._description:
            spec["info"]["description"] = self._description

        if self._servers:
            spec["servers"] = self._servers

        for route in self._routes:
            path = self._convert_path(route.path)
            method = route.method.lower()

            if path not in spec["paths"]:
                spec["paths"][path] = {}

            operation = self._build_operation(route)
            spec["paths"][path][method] = operation

        return spec

    def generate_json(self, indent: int = 2) -> str:
        """Generate the spec as formatted JSON."""
        return json.dumps(self.generate(), indent=indent, ensure_ascii=False)

    @staticmethod
    def _convert_path(path: str) -> str:
        """Convert Zephyr path params to OpenAPI format: {id:int} -> {id}."""
        import re
        return re.sub(r"\{(\w+)(?::\w+)?\}", r"{\1}", path)

    def _build_operation(self, route: Route) -> dict[str, Any]:
        """Build an OpenAPI operation object for a route."""
        operation: dict[str, Any] = {}

        if route.summary:
            operation["summary"] = route.summary
        if route.description:
            operation["description"] = route.description
        if route.tags:
            operation["tags"] = route.tags

        operation["operationId"] = route.name or route.handler.__name__

        # Extract parameters from path and handler signature
        parameters = self._extract_parameters(route)
        if parameters:
            operation["parameters"] = parameters

        # Extract request body from handler signature
        request_body = self._extract_request_body(route)
        if request_body:
            operation["requestBody"] = request_body

        # Build responses
        operation["responses"] = self._build_responses(route)

        return operation

    def _extract_parameters(self, route: Route) -> list[dict[str, Any]]:
        """Extract path and query parameters from route."""
        params: list[dict[str, Any]] = []
        import re

        # Path parameters
        for match in re.finditer(r"\{(\w+)(?::(\w+))?\}", route.path):
            name = match.group(1)
            type_name = match.group(2) or "str"

            schema = {"type": "string"}
            if type_name == "int":
                schema = {"type": "integer"}
            elif type_name == "uuid":
                schema = {"type": "string", "format": "uuid"}

            params.append({
                "name": name,
                "in": "path",
                "required": True,
                "schema": schema,
            })

        # Query parameters from handler signature
        try:
            hints = get_type_hints(route.handler)
            sig = inspect.signature(route.handler)
        except (TypeError, ValueError):
            return params

        path_param_names = {m.group(1) for m in re.finditer(r"\{(\w+)", route.path)}

        for name, param in sig.parameters.items():
            if name in path_param_names or name == "request":
                continue
            annotation = hints.get(name)
            if annotation and annotation in _TYPE_MAP:
                schema = dict(_TYPE_MAP[annotation])
                required = param.default is inspect.Parameter.empty
                query_param: dict[str, Any] = {
                    "name": name,
                    "in": "query",
                    "schema": schema,
                }
                if required:
                    query_param["required"] = True
                if param.default not in (inspect.Parameter.empty, None):
                    schema["default"] = param.default
                params.append(query_param)

        return params

    def _extract_request_body(self, route: Route) -> dict[str, Any] | None:
        """Extract request body schema if handler expects JSON body."""
        if route.method in ("GET", "HEAD", "OPTIONS", "DELETE"):
            return None

        try:
            hints = get_type_hints(route.handler)
        except (TypeError, ValueError):
            return None

        # Look for a 'body' or 'data' parameter
        for name in ("body", "data"):
            if name in hints:
                annotation = hints[name]
                schema = self._type_to_schema(annotation)
                return {
                    "required": True,
                    "content": {
                        "application/json": {"schema": schema}
                    },
                }

        return None

    def _build_responses(self, route: Route) -> dict[str, Any]:
        """Build response schemas."""
        responses: dict[str, Any] = {
            "200": {
                "description": "Successful response",
                "content": {
                    "application/json": {
                        "schema": {"type": "object"}
                    }
                },
            }
        }

        if route.response_model:
            schema = self._type_to_schema(route.response_model)
            responses["200"]["content"]["application/json"]["schema"] = schema

        return responses

    @staticmethod
    def _type_to_schema(type_: type) -> dict[str, Any]:
        """Convert a Python type to an OpenAPI schema."""
        if type_ in _TYPE_MAP:
            return dict(_TYPE_MAP[type_])

        if hasattr(type_, "__annotations__"):
            properties: dict[str, Any] = {}
            for field_name, field_type in type_.__annotations__.items():
                if field_type in _TYPE_MAP:
                    properties[field_name] = dict(_TYPE_MAP[field_type])
                else:
                    properties[field_name] = {"type": "string"}
            return {"type": "object", "properties": properties}

        return {"type": "object"}
