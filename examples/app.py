"""
Example Zephyr application demonstrating all major features.

Run with: python -m examples.app
"""

from zephyr import (
    Zephyr,
    Request,
    Response,
    JSONResponse,
    HTMLResponse,
    HTTPException,
    CORSMiddleware,
    SessionMiddleware,
    Depends,
    Router,
    StaticFiles,
)

# -- Application setup --

app = Zephyr(debug=True, template_dir="examples/templates")

# -- Middleware --

app.add_middleware(CORSMiddleware(
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
))

app.add_middleware(SessionMiddleware(secret_key="super-secret-key-change-me"))

# -- Static files --

app.mount_static("/static", StaticFiles(directory="examples/static"))

# -- Dependency Injection --


class Database:
    """Fake database for demonstration."""
    _users = {
        1: {"id": 1, "name": "Alice", "email": "alice@example.com"},
        2: {"id": 2, "name": "Bob", "email": "bob@example.com"},
    }

    def get_user(self, user_id: int) -> dict | None:
        return self._users.get(user_id)

    def list_users(self) -> list[dict]:
        return list(self._users.values())


app.injector.register_singleton(Database, Database())


def get_db(request: Request) -> Database:
    """Dependency: provides a Database instance."""
    return Database()


# -- Routes --

@app.get("/", summary="Home page")
async def index(request: Request) -> Response:
    """Serve the home page."""
    return JSONResponse({
        "message": "Welcome to Zephyr!",
        "docs": "/docs/openapi.json",
    })


@app.get("/users", summary="List all users", tags=["users"])
async def list_users(request: Request, db: Database = Depends(get_db)) -> Response:
    """Return a list of all users."""
    return JSONResponse(db.list_users())


@app.get("/users/{id:int}", summary="Get user by ID", tags=["users"])
async def get_user(request: Request, id: int, db: Database = Depends(get_db)) -> Response:
    """Return a single user by their ID."""
    user = db.get_user(id)
    if user is None:
        raise HTTPException(404, f"User {id} not found")
    return JSONResponse(user)


@app.post("/users", summary="Create a user", tags=["users"])
async def create_user(request: Request) -> Response:
    """Create a new user from JSON body."""
    data = request.json()
    return JSONResponse({"created": data}, status_code=201)


# -- API sub-router --

api_v2 = Router(prefix="/api/v2")


@api_v2.get("/health", summary="Health check", tags=["system"])
async def health(request: Request) -> Response:
    return JSONResponse({"status": "healthy"})


app.include_router(api_v2)


# -- WebSocket --

@app.websocket("/ws/echo")
async def echo_ws(ws):
    """Echo WebSocket messages back to the client."""
    async for message in ws:
        await ws.send_text(f"Echo: {message}")


# -- Error handlers --

@app.exception_handler(ValueError)
async def handle_value_error(request: Request, exc: Exception) -> Response:
    return JSONResponse(
        {"error": "Validation error", "detail": str(exc)},
        status_code=422,
    )


# -- OpenAPI --

app.setup_openapi(
    title="Zephyr Example API",
    version="0.1.0",
    description="A demonstration of the Zephyr async web framework",
)


# -- Lifecycle hooks --

@app.on_startup
async def startup() -> None:
    print("Application starting up...")


@app.on_shutdown
async def shutdown() -> None:
    print("Application shutting down...")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
