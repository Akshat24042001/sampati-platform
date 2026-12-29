"""FastAPI application."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.app.core.config import get_settings
from backend.app.core.errors import register_error_handlers
from backend.app.core.logging import CorrelationMiddleware, configure_logging
from backend.app.core.responses import ERROR_RESPONSES, Envelope, ok
from backend.app.core.static_ui import mount_ui
from backend.app.modules.access.router import router as auth_router
from backend.app.modules.access.users_router import router as users_router
from backend.app.modules.alerts.router import router as alert_apps_router
from backend.app.modules.alerts.worker import AlertWorker
from backend.app.modules.cameras.router import router as cameras_router
from backend.app.modules.detection_view.router import router as detection_router
from backend.app.modules.incidents.router import router as incidents_router
from backend.app.modules.insights.router import router as insights_router
from backend.app.modules.live.hub import make_hub
from backend.app.modules.live.router import router as live_router
from backend.app.modules.live_video.router import router as live_video_router
from backend.app.modules.logs.router import router as logs_router
from backend.app.modules.permits.router import router as permits_router
from backend.app.modules.ppe.router import router as ppe_router
from backend.app.modules.provider.router import router as provider_router
from backend.app.modules.rules.router import router as rules_router
from backend.app.modules.settings.router import router as settings_router
from backend.app.modules.today.router import router as today_router
from backend.app.modules.today.router import rule_status_router
from backend.app.modules.training.router import router as training_router
from backend.app.modules.training.worker import TrainingCleanup
from backend.app.modules.versions.router import router as versions_router
from backend.app.modules.zones.router import router as zones_router

API_PREFIX = "/api/v1"

router = APIRouter(prefix=API_PREFIX)


class HealthOut(BaseModel):
    status: str


@router.get("/health", response_model=Envelope[HealthOut])
async def health() -> JSONResponse:
    return ok({"status": "ok"})


def create_app(live_database: str | None = None) -> FastAPI:
    """`live_database` points the live channel at another database (tests)."""
    configure_logging(get_settings().log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        hub = make_hub(live_database)
        await hub.start()
        app.state.live_hub = hub
        # Tests pass a throwaway database: they never start the real alert sender.
        alerts = AlertWorker() if live_database is None else None
        if alerts is not None:
            await alerts.start()
        cleanup = TrainingCleanup() if live_database is None else None
        if cleanup is not None:
            await cleanup.start()
        try:
            yield
        finally:
            if cleanup is not None:
                await cleanup.stop()
            if alerts is not None:
                await alerts.stop()
            await hub.stop()

    app = FastAPI(title="Sampati", openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    register_error_handlers(app)
    app.add_middleware(CorrelationMiddleware)
    app.include_router(router, responses=ERROR_RESPONSES)
    app.include_router(auth_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(provider_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(users_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(logs_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(settings_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(alert_apps_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(incidents_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(cameras_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(detection_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(live_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(live_video_router, prefix=API_PREFIX)
    app.include_router(rules_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(today_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(rule_status_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(zones_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(versions_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(ppe_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(permits_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(insights_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    app.include_router(training_router, prefix=API_PREFIX, responses=ERROR_RESPONSES)
    if get_settings().serve_ui:
        mount_ui(app)
    return app


app = create_app()
