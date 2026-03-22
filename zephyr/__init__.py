"""
Zephyr — A production-quality async web framework built on raw asyncio.

No third-party web framework dependencies. Pure Python 3.11+.
"""

from .app import Zephyr
from .di.injector import Depends, DependencyInjector
from .errors import HTTPException
from .http.request import Request
from .http.response import HTMLResponse, JSONResponse, RedirectResponse, Response
from .middleware.base import Middleware
from .middleware.cors import CORSMiddleware
from .middleware.session import SessionMiddleware
from .openapi import OpenAPIGenerator
from .routing.router import Router
from .static import StaticFiles
from .template.engine import TemplateEngine
from .websocket.handler import WebSocketConnection, WebSocketDisconnect

__version__ = "0.1.0"

__all__ = [
    "Zephyr",
    "Request",
    "Response",
    "JSONResponse",
    "HTMLResponse",
    "RedirectResponse",
    "HTTPException",
    "Router",
    "Middleware",
    "CORSMiddleware",
    "SessionMiddleware",
    "Depends",
    "DependencyInjector",
    "OpenAPIGenerator",
    "StaticFiles",
    "TemplateEngine",
    "WebSocketConnection",
    "WebSocketDisconnect",
]
