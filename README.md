# Zephyr

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Dependencies](https://img.shields.io/badge/Dependencies-zero-brightgreen)
![Status](https://img.shields.io/badge/Status-Beta-yellow)

A production-quality async web framework built entirely on Python's `asyncio` — zero third-party runtime dependencies.

## Features

- **HTTP/1.1 Parser** — incremental request parser with configurable body and header limits
- **Decorator Routing** — path parameters with type constraints (`{id:int}`, `{slug}`, `{uuid:uuid}`)
- **Middleware Chain** — composable onion-model middleware (CORS, sessions, logging, custom)
- **Dependency Injection** — type-hint based with `Depends()`, caching, and nested resolution
- **WebSocket Support** — upgrade handshake, frame encoding/decoding, ping/pong
- **Template Engine** — variables, loops, conditionals, filters, includes, template inheritance
- **OpenAPI 3.1** — auto-generated spec from routes and type hints
- **Static File Serving** — MIME detection, cache headers, directory traversal protection
- **Cookie Sessions** — HMAC-signed, tamper-proof, configurable expiry
- **CORS Middleware** — origin allowlists, preflight handling, credentials support
- **Error Handling** — exception handler registry with MRO-based lookup
- **Sub-routers** — modular route grouping with prefix support

## Architecture

```mermaid
graph TB
    Client([Client]) --> Server[asyncio TCP Server]
    Server --> Parser[HTTP/1.1 Parser]
    Parser --> MW[Middleware Chain]
    MW --> CORS[CORS]
    MW --> Session[Session]
    MW --> Logging[Logging]
    MW --> Router[Router]
    Router --> Handler[Route Handler]
    Router --> WS[WebSocket Upgrade]
    Handler --> DI[Dependency Injector]
    Handler --> Templates[Template Engine]
    Handler --> Response[Response Builder]
    Server --> Static[Static Files]
    Router --> OpenAPI[OpenAPI Generator]
```

## Quick Start

### Installation

```bash
pip install -e .

# For development
pip install -e ".[dev]"
```

### Hello World

```python
from zephyr import Zephyr, Request, Response, JSONResponse

app = Zephyr()

@app.get("/")
async def index(request: Request) -> Response:
    return JSONResponse({"message": "Hello from Zephyr!"})

app.run()
```

### Path Parameters & Dependency Injection

```python
from zephyr import Zephyr, Request, Response, JSONResponse, Depends

app = Zephyr()

class UserService:
    def get(self, id: int) -> dict:
        return {"id": id, "name": "Alice"}

def get_service(request: Request) -> UserService:
    return UserService()

@app.get("/users/{id:int}")
async def get_user(request: Request, id: int, svc: UserService = Depends(get_service)) -> Response:
    return JSONResponse(svc.get(id))
```

### WebSocket

```python
@app.websocket("/ws/echo")
async def echo(ws):
    async for message in ws:
        await ws.send_text(f"Echo: {message}")
```

### Middleware & OpenAPI

```python
from zephyr import CORSMiddleware, SessionMiddleware

app.add_middleware(CORSMiddleware(allow_origins=["*"]))
app.add_middleware(SessionMiddleware(secret_key="change-me"))

app.setup_openapi(title="My API", version="1.0.0")
# Spec available at /docs/openapi.json
```

## Project Structure

```
async-web-framework/
├── zephyr/
│   ├── __init__.py         # Public API exports
│   ├── app.py              # Core application and TCP server
│   ├── errors.py           # HTTPException and handler registry
│   ├── openapi.py          # OpenAPI 3.1 spec generator
│   ├── static.py           # Static file serving
│   ├── http/
│   │   ├── parser.py       # Incremental HTTP/1.1 parser
│   │   ├── request.py      # Request object (JSON, form, cookies)
│   │   ├── response.py     # Response, JSONResponse, HTMLResponse, Redirect
│   │   └── status.py       # HTTP status codes
│   ├── routing/
│   │   ├── router.py       # Router with sub-router support
│   │   └── route.py        # Route matching and parameter extraction
│   ├── middleware/
│   │   ├── base.py         # Middleware base class and chain
│   │   ├── cors.py         # CORS middleware
│   │   ├── session.py      # Cookie session middleware
│   │   └── logging.py      # Request logging middleware
│   ├── di/
│   │   └── injector.py     # Dependency injection container
│   ├── template/
│   │   └── engine.py       # Template engine (loops, conditionals, inheritance)
│   └── websocket/
│       ├── frame.py        # WebSocket frame encoding/decoding
│       └── handler.py      # WebSocket connection handler
├── examples/
│   ├── app.py              # Full-featured example application
│   ├── static/             # Example static assets
│   └── templates/          # Example templates
├── tests/                  # pytest + pytest-asyncio test suite
└── pyproject.toml
```

## Tech Stack

| Component | Details |
|---|---|
| Language | Python 3.11+ |
| Async runtime | `asyncio` (stdlib) |
| Runtime deps | None |
| Testing | pytest, pytest-asyncio |
| Build | setuptools |

## License

MIT
