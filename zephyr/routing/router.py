"""
URL Router.

Maps HTTP method + path combinations to handler functions.
Supports route groups (prefixes), method-specific decorators,
and named routes for URL generation.
"""

from __future__ import annotations

from typing import Any, Callable, Awaitable

from ..http.request import Request
from ..http.response import Response
from .route import Handler, Route, RouteMatch


class Router:
    """
    Route registry and URL dispatcher.

    Usage:
        router = Router()

        @router.get("/users/{id:int}")
        async def get_user(request: Request, id: int) -> Response:
            ...
    """

    __slots__ = ("_routes", "_prefix", "_name_map")

    def __init__(self, prefix: str = "") -> None:
        self._routes: list[Route] = []
        self._prefix = prefix.rstrip("/")
        self._name_map: dict[str, Route] = {}

    @property
    def routes(self) -> list[Route]:
        return list(self._routes)

    def add_route(
        self,
        method: str,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        summary: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        response_model: type | None = None,
    ) -> Route:
        """Register a route."""
        full_path = self._prefix + path
        route = Route(
            method=method.upper(),
            path=full_path,
            handler=handler,
            name=name or handler.__name__,
            summary=summary or _extract_summary(handler),
            description=description,
            tags=tags or [],
            response_model=response_model,
        )
        self._routes.append(route)
        if route.name:
            self._name_map[route.name] = route
        return route

    def route(
        self,
        path: str,
        method: str = "GET",
        **kwargs: Any,
    ) -> Callable[[Handler], Handler]:
        """Decorator to register a route."""
        def decorator(handler: Handler) -> Handler:
            self.add_route(method, path, handler, **kwargs)
            return handler
        return decorator

    def get(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="GET", **kwargs)

    def post(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="POST", **kwargs)

    def put(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="PUT", **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="DELETE", **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="PATCH", **kwargs)

    def options(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="OPTIONS", **kwargs)

    def head(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self.route(path, method="HEAD", **kwargs)

    def resolve(self, method: str, path: str) -> RouteMatch | None:
        """
        Find a matching route for the given method and path.

        Returns the first match found, or None.
        """
        method = method.upper()
        for route in self._routes:
            if route.method != method:
                continue
            match = route.match(path)
            if match is not None:
                return match
        return None

    def has_path(self, path: str) -> list[str]:
        """Return the list of methods registered for a given path."""
        methods: list[str] = []
        for route in self._routes:
            match = route.match(path)
            if match is not None:
                methods.append(route.method)
        return methods

    def include_router(self, router: Router) -> None:
        """Mount another router's routes into this one."""
        for route in router._routes:
            self._routes.append(route)
            if route.name:
                self._name_map[route.name] = route

    def url_for(self, name: str, **params: Any) -> str:
        """Generate a URL for a named route."""
        route = self._name_map.get(name)
        if route is None:
            raise KeyError(f"No route named {name!r}")
        path = route.path
        for key, value in params.items():
            # Replace {key} or {key:type} patterns
            import re
            path = re.sub(rf"\{{{key}(?::\w+)?\}}", str(value), path)
        return path


def _extract_summary(handler: Handler) -> str | None:
    """Extract first line of docstring as summary."""
    doc = getattr(handler, "__doc__", None)
    if doc:
        return doc.strip().split("\n")[0].strip()
    return None
