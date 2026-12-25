"""Local API for Vision Studio. Bind to loopback only."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import bridge_routes, input_routes, system
from .assets import build_assets_router
from .config import ALLOWED_ORIGINS, APP_VERSION
from .services import app_services, get_services
from .workbench import router as workbench_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.services = app_services
    try:
        yield
    finally:
        app_services.runner.stop()
        app_services.input.release_all()


app = FastAPI(title="RuneScape Vision Studio", version=APP_VERSION, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def local_api(request: Request, call_next):
    # Cross-origin browser pages must not be able to initiate capture.
    origin = request.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        return JSONResponse({"detail": "Only the local Vision Studio origin is allowed."}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(system.router)
app.include_router(input_routes.router)
app.include_router(bridge_routes.router)
app.include_router(workbench_router)
app.include_router(build_assets_router(lambda: app_services.windows()))

# Backwards-compatible accessor for external scripts and tests.
services = get_services()
