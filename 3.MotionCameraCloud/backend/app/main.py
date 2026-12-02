"""MotionCam API entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from .config import get_settings
from .db import engine
from .docs import docs_router
from .media_store import resume_pending
from .middleware import SecurityHeadersMiddleware
from .ratelimit import limiter
from .routers import auth, device, live, media, users

settings = get_settings()
log = logging.getLogger("motioncam")
logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await resume_pending()
    yield
    await engine.dispose()


app = FastAPI(
    title="MotionCam API",
    version="0.2.0",
    lifespan=lifespan,
    # FastAPI's public docs are switched off; app.docs serves them to admins only
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Middleware (last added runs first)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
# No CORS middleware on purpose: the frontend is served from the same origin,
# so cross-origin browser requests are refused by default.

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(media.router)
app.include_router(device.router)
app.include_router(live.router)

# API docs: admins only, and never in production
if not settings.is_production:
    app.include_router(docs_router(app))


@app.get("/api/health", tags=["health"])
async def health() -> dict:
    """Liveness check: the API process is up."""
    return {"status": "ok"}


@app.get("/api/health/db", tags=["health"])
async def health_db():
    """Readiness check: the database is reachable."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"database": "ok"}
    except Exception:
        # Log details server-side; never leak them to the client
        log.exception("Database health check failed")
        return JSONResponse(status_code=503, content={"database": "unavailable"})
