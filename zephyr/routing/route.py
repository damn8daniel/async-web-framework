"""
Route definition and pattern matching.

Supports path parameters with `{name}` syntax, compiled to regex
for efficient matching. Optionally supports type constraints
like `{id:int}`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable

from ..http.request import Request
from ..http.response import Response

Handler = Callable[..., Awaitable[Response]]

# Type converters for path parameter constraints
TYPE_CONVERTERS: dict[str, tuple[str, type]] = {
    "int": (r"\d+", int),
    "str": (r"[^/]+", str),
    "path": (r".+", str),
    "uuid": (
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        str,
    ),
}


@dataclass(frozen=True, slots=True)
class RouteMatch:
    """Result of matching a URL path against a route pattern."""

    route: Route
    path_params: dict[str, Any]


@dataclass(slots=True)
class Route:
    """
    A single route definition binding a method + path pattern to a handler.
    """

    method: str
    path: str
    handler: Handler
    name: str | None = None
    summary: str | None = None
    description: str | None = None
    tags: list[str] = field(default_factory=list)
    response_model: type | None = None

    _pattern: re.Pattern[str] = field(init=False, repr=False)
    _param_names: list[str] = field(init=False, repr=False)
    _param_converters: dict[str, type] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        pattern, names, converters = self._compile_path(self.path)
        object.__setattr__(self, "_pattern", pattern)
        object.__setattr__(self, "_param_names", names)
        object.__setattr__(self, "_param_converters", converters)

    @staticmethod
    def _compile_path(
        path: str,
    ) -> tuple[re.Pattern[str], list[str], dict[str, type]]:
        """
        Compile a path pattern like '/users/{id:int}/posts/{slug}'
        into a regex, extracting parameter names and type converters.
        """
        param_pattern = re.compile(r"\{(\w+)(?::(\w+))?\}")
        names: list[str] = []
        converters: dict[str, type] = {}
        regex_parts: list[str] = ["^"]
        last_end = 0

        for match in param_pattern.finditer(path):
            start, end = match.span()
            # Escape the literal prefix
            regex_parts.append(re.escape(path[last_end:start]))

            param_name = match.group(1)
            type_name = match.group(2) or "str"

            if type_name not in TYPE_CONVERTERS:
                raise ValueError(
                    f"Unknown path parameter type: {type_name!r}. "
                    f"Valid types: {', '.join(TYPE_CONVERTERS)}"
                )

            regex_str, converter = TYPE_CONVERTERS[type_name]
            regex_parts.append(f"(?P<{param_name}>{regex_str})")
            names.append(param_name)
            converters[param_name] = converter
            last_end = end

        regex_parts.append(re.escape(path[last_end:]))
        regex_parts.append("$")

        return re.compile("".join(regex_parts)), names, converters

    def match(self, path: str) -> RouteMatch | None:
        """Try to match a URL path. Returns RouteMatch or None."""
        m = self._pattern.match(path)
        if m is None:
            return None

        params: dict[str, Any] = {}
        for name in self._param_names:
            raw = m.group(name)
            converter = self._param_converters.get(name, str)
            try:
                params[name] = converter(raw)
            except (ValueError, TypeError):
                return None

        return RouteMatch(route=self, path_params=params)
