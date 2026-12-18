"""FastAPI application."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse

from backend.app.core.config import get_settings
from backend.app.core.errors import register_error_handlers
from backend.app.core.logging import CorrelationMiddleware, configure_logging
from backend.app.core.responses import ok
from backend.app.modules.access.router import router as auth_router
from backend.app.modules.logs.router import router as logs_router
from backend.app.modules.settings.router import router as settings_router

API_PREFIX = "/api/v1"

router = APIRouter(prefix=API_PREFIX)


@router.get("/health")
async def health() -> JSONResponse:
    return ok({"status": "ok"})


def create_app() -> FastAPI:
    configure_logging(get_settings().log_level)
    app = FastAPI(title="Sampati", docs_url=None, redoc_url=None)
    register_error_handlers(app)
    app.add_middleware(CorrelationMiddleware)
    app.include_router(router)
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(logs_router, prefix=API_PREFIX)
    app.include_router(settings_router, prefix=API_PREFIX)
    return app


app = create_app()
