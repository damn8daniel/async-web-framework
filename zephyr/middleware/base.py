"""
Middleware base class and chain composition.

Middleware follows an onion model: each middleware wraps the next,
allowing pre-processing of requests and post-processing of responses.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Awaitable

from ..http.request import Request
from ..http.response import Response

# The inner handler callable type
NextHandler = Callable[[Request], Awaitable[Response]]


class Middleware(ABC):
    """
    Abstract base class for middleware.

    Subclasses implement `__call__` which receives the request
    and a `call_next` function to invoke the next middleware/handler.
    """

    @abstractmethod
    async def __call__(
        self, request: Request, call_next: NextHandler
    ) -> Response:
        """Process the request and optionally delegate to the next handler."""
        ...


class MiddlewareChain:
    """
    Composes a list of middleware into a single callable chain.

    Middleware is applied in FIFO order: the first middleware added
    is the outermost wrapper.
    """

    __slots__ = ("_middlewares",)

    def __init__(self) -> None:
        self._middlewares: list[Middleware] = []

    def add(self, middleware: Middleware) -> None:
        """Append middleware to the chain."""
        self._middlewares.append(middleware)

    def wrap(self, handler: NextHandler) -> NextHandler:
        """
        Wrap the final handler with all registered middleware,
        returning the outermost callable.
        """
        current = handler
        # Build from inside out — last added middleware is closest to handler
        for mw in reversed(self._middlewares):
            current = self._make_next(mw, current)
        return current

    @staticmethod
    def _make_next(mw: Middleware, next_handler: NextHandler) -> NextHandler:
        async def wrapped(request: Request) -> Response:
            return await mw(request, next_handler)
        return wrapped
