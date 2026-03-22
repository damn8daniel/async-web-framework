"""
Request logging middleware.

Logs method, path, status code, and response time for every request.
"""

from __future__ import annotations

import logging
import time

from ..http.request import Request
from ..http.response import Response
from .base import Middleware, NextHandler

logger = logging.getLogger("zephyr.access")


class LoggingMiddleware(Middleware):
    """
    Access log middleware.

    Logs each request with timing information at INFO level.
    """

    async def __call__(
        self, request: Request, call_next: NextHandler
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000

        logger.info(
            '%s %s -> %d (%.1fms)',
            request.method,
            request.path,
            response.status_code,
            elapsed_ms,
        )
        return response
