from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from app.api.v1.mcp_oauth import oauth_router
from app.api.v1.router import api_v1_public_router, api_v1_router
from app.core.auth import validate_startup_security
from app.core.config import settings
from app.core.database import SessionLocal  # noqa: F401 - re-exported for test overrides & MCP context
from app.core.extensions import load_extensions

load_extensions()
from app.mcp import (
    PublicMcpCorsMiddleware,
    clear_active_session_manager,
    create_mcp_session_manager,
    mcp_asgi_app,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_startup_security()

    session_manager = create_mcp_session_manager()
    try:
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(session_manager.run())
            yield
    finally:
        clear_active_session_manager()


APP_VERSION = "1.1.0"  # x-release-please-version

app = FastAPI(title="Itera API", version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["WWW-Authenticate", "Mcp-Session-Id"],
)
# Outer CORS handler for public MCP / OAuth discovery endpoints (runs before CORSMiddleware)
app.add_middleware(PublicMcpCorsMiddleware)

app.include_router(oauth_router)
app.include_router(api_v1_public_router)
app.include_router(api_v1_router)

# Register Streamable HTTP MCP ASGI endpoint on both /mcp and /mcp/ (no 307 redirect)
app.router.routes.append(
    Route("/mcp", endpoint=mcp_asgi_app, methods=["GET", "POST", "DELETE", "OPTIONS"])
)
app.router.routes.append(
    Route("/mcp/", endpoint=mcp_asgi_app, methods=["GET", "POST", "DELETE", "OPTIONS"])
)


@app.get("/health")
def health() -> dict[str, str]:
    """Healthcheck endpoint."""
    return {"status": "ok"}
