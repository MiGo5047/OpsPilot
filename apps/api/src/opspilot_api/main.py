"""FastAPI application: one deployable, modules mounted as routers."""

import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from opspilot_api.ai.router import router as ai_router
from opspilot_api.audit.router import router as audit_router
from opspilot_api.auth.router import router as auth_router
from opspilot_api.core.config import get_settings
from opspilot_api.core.telemetry import setup_telemetry
from opspilot_api.imports.router import router as imports_router
from opspilot_api.inventory.router import router as inventory_router
from opspilot_api.proposals.router import router as proposals_router

log = logging.getLogger("opspilot")


def create_app() -> FastAPI:
    settings = get_settings()
    setup_telemetry("opspilot-api")
    public_docs = settings.environment in ("local", "test")
    app = FastAPI(
        title="OpsPilot API",
        version="0.1.0",
        docs_url="/docs" if public_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if public_docs else None,
    )

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        try:
            response = await call_next(request)
        except Exception:
            log.exception("Unhandled error request_id=%s", request_id)
            response = JSONResponse({"detail": "Internal error", "request_id": request_id}, 500)
        response.headers["x-request-id"] = request_id
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["x-frame-options"] = "DENY"
        response.headers["referrer-policy"] = "strict-origin-when-cross-origin"
        response.headers["cache-control"] = "no-store"
        if settings.cookie_secure:
            response.headers["strict-transport-security"] = "max-age=63072000; includeSubDomains"
        return response

    @app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    for r in (
        auth_router,
        inventory_router,
        imports_router,
        ai_router,
        proposals_router,
        audit_router,
    ):
        app.include_router(r)
    return app


app = create_app()
