# Zephyr

A production-quality async web framework built entirely on Python's `asyncio` — no third-party web framework dependencies.

## Features

- **HTTP/1.1 Parser** — incremental request parser with body and header limits
- **Decorator-based Router** — path parameters with type constraints (`{id:int}`, `{slug}`, `{uuid:uuid}`)
- **Middleware Chain** — composable onion-model middleware (CORS, sessions, logging, custom)
- **Request/Response Objects** — typed objects with JSON, form, cookie support
- **Static File Serving** — MIME detection, cache headers, directory traversal protection
- **Template Engine** — variables, loops, conditionals, filters, includes, inheritance
- **WebSocket Support** — upgrade handshake, frame encoding/decoding, ping/pong
- **Cookie Sessions** — HMAC-signed, tamper-proof, configurable
- **CORS Middleware** — origin allowlists, preflight handling, credentials
- **Error Handling** — exception handler registry with MRO-based lookup
- **Dependency Injection** — type-hint based with `Depends()`, caching, nested resolution
- **OpenAPI 3.1 Generation** — auto-generates spec from routes and type hints

## Requirements

Python 3.11+

## Quick Start

```python
from zephyr import Zephyr, Request, Response, JSONResponse

app = Zephyr()

@app.get("/")
async def index(request: Request) -> Response:
    return JSONResponse({"message": "Hello from Zephyr!"})

@app.get("/users/{id:int}")
async def get_user(request: Request, id: int) -> Response:
    return JSONResponse({"id": id})

app.run()
```

## Installation

```bash
pip install -e .

# For development
pip install -e ".[dev]"
```

## Running Tests

```bash
pytest
```

## License

MIT
