"""FastAPI application factory."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from avp import __version__, errors
from avp.bootstrap import initialize
from avp.config import Settings, load_settings
from avp.logging_setup import get_logger, log, setup_logging
from avp.service.routes import router
from avp.service.routes_m2 import router as router_m2
from avp.service.routes_m3 import router as router_m3
from avp.service.routes_m4 import router as router_m4
from avp.service.routes_m5 import router as router_m5
from avp.service.routes_m6 import router as router_m6

log_ = get_logger("avp.service")

_DESCRIPTION = (
    "M1 infrastructure + M2 content intelligence + M3 creative production + "
    "M4 media engineering + M5 QA/editorial/approval + P4 distribution: "
    "jobs + state machine, asset registry, local storage, allowance ledger, "
    "operation keys, LangGraph orchestration; idea -> validated manifest; "
    "characters/voice/references; generation requests; deterministic FFmpeg "
    "timeline rendering; QA, review, revision and render-bound approvals; "
    "platform-adapter distribution (YouTube first) consuming exact approved "
    "renders. SQLite is the sole authoritative production-state store. No "
    "live provider calls; paid operations are structurally blocked while "
    "paid_ops_enabled=false."
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    setup_logging(settings)
    initialize(settings)  # migrations + storage layout + default allowance window

    if settings.paid_ops_enabled:
        # Owner-ceremony marker: M1 ships with the flag false (structural block).
        log(log_, 30, "PAID OPERATIONS ENABLED - explicit owner ceremony expected",
            env=settings.env_name)

    app = FastAPI(
        title="AI Video Production System",
        version=__version__,
        description=_DESCRIPTION,
    )
    app.state.settings = settings
    app.include_router(router)
    app.include_router(router_m2)
    app.include_router(router_m3)
    app.include_router(router_m4)
    app.include_router(router_m5)
    app.include_router(router_m6)

    # The Studio is a thin UI over this same application and API. Its static
    # assets are packaged with avp; browser code never accesses SQLite.
    studio_static = Path(__file__).resolve().parent.parent / "web" / "static"
    app.mount("/studio", StaticFiles(directory=studio_static, html=True),
              name="studio")

    @app.get("/", include_in_schema=False)
    def studio_home():
        return RedirectResponse(url="/studio/")

    @app.exception_handler(errors.AVPError)
    async def avp_error_handler(request: Request, exc: errors.AVPError):
        return JSONResponse(status_code=exc.status, content=exc.envelope())

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {
                "code": "REQUEST_VALIDATION_FAILED",
                "message": "Request validation failed",
                "detail": json_safe(exc.errors()),
            }},
        )

    @app.exception_handler(Exception)
    async def internal_handler(request: Request, exc: Exception):
        log(log_, 40, "unhandled exception", error=repr(exc),
            path=str(request.url.path))
        return JSONResponse(
            status_code=500,
            content={"error": {
                "code": "INTERNAL_ERROR",
                "message": "Internal error; see service logs (no secrets logged)",
            }},
        )

    return app


def json_safe(value):
    try:
        return [{"type": e.get("type"), "loc": [str(x) for x in e.get("loc", [])],
                 "msg": e.get("msg")} for e in value]
    except Exception:
        return str(value)
