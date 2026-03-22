"""
Zephyr Application — the central orchestrator.

Ties together routing, middleware, error handling, dependency injection,
static files, templates, WebSocket, and the asyncio TCP server.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from pathlib import Path
from typing import Any, Callable, Awaitable, Type

from .di.injector import DependencyInjector
from .errors import ExceptionHandlerRegistry, HTTPException
from .http.parser import HttpParser, HttpParseError
from .http.request import Request
from .http.response import JSONResponse, Response
from .middleware.base import Middleware, MiddlewareChain, NextHandler
from .openapi import OpenAPIGenerator
from .routing.router import Router
from .static import StaticFiles
from .template.engine import TemplateEngine
from .websocket.handler import WebSocketConnection

logger = logging.getLogger("zephyr")

Handler = Callable[..., Awaitable[Response]]


class Zephyr:
    """
    The Zephyr ASGI-like application.

    Usage:
        app = Zephyr()

        @app.get("/")
        async def index(request: Request) -> Response:
            return JSONResponse({"message": "Hello, World!"})

        app.run()
    """

    __slots__ = (
        "_router",
        "_middleware_chain",
        "_exception_handlers",
        "_injector",
        "_template_engine",
        "_static_handlers",
        "_ws_routes",
        "_openapi_generator",
        "_on_startup",
        "_on_shutdown",
        "_debug",
        "_server",
    )

    def __init__(
        self,
        debug: bool = False,
        template_dir: str | Path | None = None,
    ) -> None:
        self._router = Router()
        self._middleware_chain = MiddlewareChain()
        self._exception_handlers = ExceptionHandlerRegistry(debug=debug)
        self._injector = DependencyInjector()
        self._template_engine: TemplateEngine | None = None
        self._static_handlers: dict[str, StaticFiles] = {}
        self._ws_routes: dict[str, Callable[..., Any]] = {}
        self._openapi_generator: OpenAPIGenerator | None = None
        self._on_startup: list[Callable[[], Awaitable[None]]] = []
        self._on_shutdown: list[Callable[[], Awaitable[None]]] = []
        self._debug = debug
        self._server: asyncio.Server | None = None

        if template_dir:
            self._template_engine = TemplateEngine(template_dir)

    # -- Properties --

    @property
    def router(self) -> Router:
        return self._router

    @property
    def injector(self) -> DependencyInjector:
        return self._injector

    @property
    def template_engine(self) -> TemplateEngine | None:
        return self._template_engine

    # -- Route decorators --

    def get(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self._router.get(path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self._router.post(path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self._router.put(path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self._router.delete(path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Callable[[Handler], Handler]:
        return self._router.patch(path, **kwargs)

    def route(
        self, path: str, method: str = "GET", **kwargs: Any
    ) -> Callable[[Handler], Handler]:
        return self._router.route(path, method=method, **kwargs)

    # -- WebSocket routes --

    def websocket(self, path: str) -> Callable:
        """Register a WebSocket handler."""
        def decorator(handler: Callable) -> Callable:
            self._ws_routes[path] = handler
            return handler
        return decorator

    # -- Middleware --

    def add_middleware(self, middleware: Middleware) -> None:
        """Add middleware to the processing chain."""
        self._middleware_chain.add(middleware)

    # -- Error handlers --

    def exception_handler(
        self, exc_type: Type[Exception]
    ) -> Callable:
        """Decorator to register an exception handler."""
        def decorator(handler: Callable) -> Callable:
            self._exception_handlers.add(exc_type, handler)
            return handler
        return decorator

    # -- Static files --

    def mount_static(
        self,
        prefix: str,
        static_files: StaticFiles,
    ) -> None:
        """Mount a static file handler at a URL prefix."""
        prefix = prefix.rstrip("/")
        self._static_handlers[prefix] = static_files

    # -- Sub-routers --

    def include_router(self, router: Router) -> None:
        """Include routes from another router."""
        self._router.include_router(router)

    # -- Lifecycle hooks --

    def on_startup(self, func: Callable[[], Awaitable[None]]) -> Callable:
        self._on_startup.append(func)
        return func

    def on_shutdown(self, func: Callable[[], Awaitable[None]]) -> Callable:
        self._on_shutdown.append(func)
        return func

    # -- OpenAPI --

    def setup_openapi(
        self,
        title: str = "Zephyr API",
        version: str = "1.0.0",
        description: str = "",
        docs_path: str = "/docs/openapi.json",
    ) -> None:
        """Enable OpenAPI spec generation and serve it at docs_path."""
        self._openapi_generator = OpenAPIGenerator(
            title=title,
            version=version,
            description=description,
            routes=self._router.routes,
        )

        @self._router.get(docs_path, name="openapi_spec", tags=["docs"])
        async def openapi_spec(request: Request) -> Response:
            spec = self._openapi_generator.generate()
            return JSONResponse(spec)

    # -- Request handling --

    async def _handle_request(self, request: Request) -> Response:
        """Core request handler with routing and DI."""
        # Check static files first
        for prefix, handler in self._static_handlers.items():
            if request.path.startswith(prefix + "/"):
                file_path = request.path[len(prefix):]
                return await handler.handle(request, file_path)

        # Route matching
        match = self._router.resolve(request.method, request.path)
        if match is None:
            # Check if path exists with other methods -> 405
            allowed = self._router.has_path(request.path)
            if allowed:
                return Response(
                    body="Method Not Allowed",
                    status_code=405,
                    headers={"Allow": ", ".join(allowed)},
                )
            raise HTTPException(404, f"Not Found: {request.path}")

        request.path_params = match.path_params

        # Resolve dependencies
        kwargs = await self._injector.resolve(
            match.route.handler, request, match.path_params
        )

        return await match.route.handler(**kwargs)

    async def _dispatch(self, request: Request) -> Response:
        """Full dispatch pipeline: middleware -> handler -> error handling."""
        try:
            wrapped = self._middleware_chain.wrap(self._handle_request)
            return await wrapped(request)
        except HTTPException as exc:
            return await self._exception_handlers.handle(request, exc)
        except Exception as exc:
            logger.exception("Unhandled exception in request handler")
            return await self._exception_handlers.handle(request, exc)

    # -- Connection handling --

    async def _handle_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Handle a single TCP connection."""
        parser = HttpParser()
        try:
            while True:
                data = await asyncio.wait_for(reader.read(8192), timeout=30.0)
                if not data:
                    break

                try:
                    parsed = parser.feed(data)
                except HttpParseError as exc:
                    error_resp = Response(
                        body=exc.args[0],
                        status_code=exc.status_code,
                    )
                    writer.write(error_resp.to_bytes())
                    await writer.drain()
                    break

                if parsed is None:
                    continue

                request = Request.from_parsed(parsed)

                # Check for WebSocket upgrade
                if self._is_ws_upgrade(request):
                    await self._handle_ws_upgrade(request, reader, writer)
                    return

                response = await self._dispatch(request)
                writer.write(response.to_bytes())
                await writer.drain()

                # HTTP/1.0 or Connection: close -> close
                conn = request.headers.get("connection", "").lower()
                if request.version == "HTTP/1.0" or conn == "close":
                    break

        except asyncio.TimeoutError:
            timeout_resp = Response("Request Timeout", status_code=408)
            try:
                writer.write(timeout_resp.to_bytes())
                await writer.drain()
            except Exception:
                pass
        except ConnectionResetError:
            pass
        except Exception:
            logger.exception("Connection handler error")
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    def _is_ws_upgrade(self, request: Request) -> bool:
        """Check if the request is a WebSocket upgrade."""
        upgrade = request.headers.get("upgrade", "").lower()
        connection = request.headers.get("connection", "").lower()
        return upgrade == "websocket" and "upgrade" in connection

    async def _handle_ws_upgrade(
        self,
        request: Request,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Handle WebSocket upgrade and hand off to the WS handler."""
        handler = self._ws_routes.get(request.path)
        if handler is None:
            resp = Response("Not Found", status_code=404)
            writer.write(resp.to_bytes())
            await writer.drain()
            return

        ws_key = request.headers.get("sec-websocket-key", "")
        ws = WebSocketConnection(reader, writer)
        await ws.accept(ws_key)

        try:
            await handler(ws)
        except Exception:
            logger.exception("WebSocket handler error")
        finally:
            await ws.close()

    # -- Server lifecycle --

    async def _start(self, host: str, port: int) -> None:
        """Start the async TCP server."""
        for hook in self._on_startup:
            await hook()

        self._server = await asyncio.start_server(
            self._handle_connection,
            host=host,
            port=port,
        )

        addrs = ", ".join(str(s.getsockname()) for s in self._server.sockets)
        logger.info("Zephyr server running on %s", addrs)
        print(f"Zephyr running on http://{host}:{port}")

        async with self._server:
            await self._server.serve_forever()

    async def _stop(self) -> None:
        """Graceful shutdown."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()

        for hook in self._on_shutdown:
            await hook()

        logger.info("Zephyr server stopped")

    def run(
        self,
        host: str = "0.0.0.0",
        port: int = 8000,
    ) -> None:
        """
        Run the server (blocking).

        Handles SIGINT/SIGTERM for graceful shutdown.
        """
        logging.basicConfig(
            level=logging.DEBUG if self._debug else logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(
                    sig, lambda: asyncio.ensure_future(self._stop())
                )
        except NotImplementedError:
            pass  # Windows

        try:
            loop.run_until_complete(self._start(host, port))
        except KeyboardInterrupt:
            pass
        finally:
            loop.run_until_complete(self._stop())
            loop.close()
