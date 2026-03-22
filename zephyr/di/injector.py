"""
Type-hint based dependency injection system.

Resolves handler parameters by inspecting type annotations. Supports
factory functions, singletons, and nested dependencies via `Depends()`.
"""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar, get_type_hints

from ..http.request import Request
from ..http.response import Response

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Depends:
    """
    Marker for dependency injection.

    Usage in handler signature:
        async def handler(db: Database = Depends(get_database)):
            ...
    """
    dependency: Callable[..., Any]
    use_cache: bool = True


class DependencyInjector:
    """
    Resolves handler function parameters via type hints and Depends markers.

    Supports:
    - Automatic Request injection for `request: Request` params
    - `Depends(factory)` for factory-based injection
    - Registered singletons by type
    - Path parameters by name
    """

    __slots__ = ("_singletons", "_factories")

    def __init__(self) -> None:
        self._singletons: dict[type, Any] = {}
        self._factories: dict[type, Callable[..., Any]] = {}

    def register_singleton(self, type_: type[T], instance: T) -> None:
        """Register a singleton instance for a given type."""
        self._singletons[type_] = instance

    def register_factory(
        self, type_: type[T], factory: Callable[..., T]
    ) -> None:
        """Register a factory function for a given type."""
        self._factories[type_] = factory

    async def resolve(
        self,
        handler: Callable[..., Any],
        request: Request,
        path_params: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Resolve all parameters for a handler function.

        Returns a dict of parameter_name -> resolved_value ready
        to be passed as **kwargs to the handler.
        """
        sig = inspect.signature(handler)
        hints = get_type_hints(handler) if hasattr(handler, "__annotations__") else {}
        resolved: dict[str, Any] = {}
        cache: dict[int, Any] = {}  # Cache for Depends with use_cache=True

        for name, param in sig.parameters.items():
            annotation = hints.get(name)

            # Skip if already provided as path param
            if name in path_params:
                resolved[name] = path_params[name]
                continue

            # Check for Depends() default
            if isinstance(param.default, Depends):
                dep = param.default
                dep_id = id(dep.dependency)

                if dep.use_cache and dep_id in cache:
                    resolved[name] = cache[dep_id]
                else:
                    value = await self._call_dependency(
                        dep.dependency, request, path_params, cache
                    )
                    if dep.use_cache:
                        cache[dep_id] = value
                    resolved[name] = value
                continue

            # Inject Request object
            if annotation is Request or name == "request":
                resolved[name] = request
                continue

            # Check registered singletons
            if annotation and annotation in self._singletons:
                resolved[name] = self._singletons[annotation]
                continue

            # Check registered factories
            if annotation and annotation in self._factories:
                factory = self._factories[annotation]
                value = await self._call_dependency(
                    factory, request, path_params, cache
                )
                resolved[name] = value
                continue

            # Use default if available
            if param.default is not inspect.Parameter.empty:
                resolved[name] = param.default

        return resolved

    async def _call_dependency(
        self,
        dep: Callable[..., Any],
        request: Request,
        path_params: dict[str, Any],
        cache: dict[int, Any],
    ) -> Any:
        """Call a dependency factory, resolving its own dependencies recursively."""
        sub_kwargs = await self.resolve(dep, request, path_params)
        result = dep(**sub_kwargs)
        if asyncio.iscoroutine(result):
            result = await result
        return result
