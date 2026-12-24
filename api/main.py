"""Balady Watch HTTP API: the app, its middleware and the versioned routers.

Run: uvicorn api.main:app --reload
"""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import engine
from app.llm_startup import check_llm_config
from app.logging_setup import configure_logging
from app.models import init_db
from app.runtime import refuse_sqlite
from app.services.storage import StorageConfigError

from .admin import NEXT_CURSOR_HEADER
from .admin import router as admin_router
from .admin_case_settings import router as admin_case_settings_router
from .admin_robot_clients import router as admin_robot_clients_router
from .admin_robots import router as admin_robots_router
from .admin_triggers import router as admin_triggers_router
from .audit_denied import install as audit_refusals
from .batch import router as batch_router
from .branches import router as branches_router
from .cases import TOTAL_HEADER
from .cases import router as cases_router
from .dashboard import router as dashboard_router
from .errors import CodedError, coded_error_handler
from .failsafe import InternalErrorMiddleware, docs_urls
from .imports import router as imports_router
from .intake import router as intake_router
from .limits import BodyCapMiddleware
from .request_context import RequestContextMiddleware
from .robots import callbacks as robot_callbacks
from .robots import router as robots_router
from .robots import web_origins
from .routes_core import router as core_router
from .rpa_console import router as rpa_console_router
from .stream import router as stream_router
from .system import router as system_router
from .tasks import router as tasks_router
from .tasks_masar import router as tasks_masar_router
from .versioning import DeprecatedAliasMiddleware, alias_patterns, mount
from .violations import router as violations_router

configure_logging()                 # LOG_FORMAT=json|text, secrets redacted (app/logging_setup.py)
log = logging.getLogger("balady_watch.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    refuse_sqlite(engine.dialect.name)
    check_https()
    check_llm_config()          # production without an LLM, or the offline fake outside local/test
    init_db()
    yield


def check_https() -> None:
    """APP_ENV=production serves over HTTPS only (Robot JS pages and robot callbacks)."""
    from app.services.robots import insecure_urls, rpa_settings
    if os.getenv("APP_ENV", "development") != "production":
        return
    bad = insecure_urls([*web_origins(), rpa_settings().callback_base_url])
    if bad:
        raise RuntimeError(f"APP_ENV=production needs HTTPS URLs, got: {', '.join(bad)} "
                           "(WEB_ORIGINS, RPA_CALLBACK_BASE_URL)")


app = FastAPI(title="Balady Watch API", version="0.1.0", lifespan=lifespan, debug=False,
              **docs_urls())


def _openapi() -> dict:
    """The generated schema: every error status documented (api/errors.py), the case
    stream's events as a clean union."""
    from .errors import document_errors
    from .stream import event_stream_schema
    if app.openapi_schema is None:
        app.openapi_schema = event_stream_schema(document_errors(_generate_openapi(),
                                                                 app.routes))
    return app.openapi_schema


STORAGE_UNAVAILABLE = "تخزين الملفات غير متاح حاليًا لخلل في الإعداد؛ يُرجى إبلاغ مسؤول النظام."


@app.exception_handler(StorageConfigError)
async def _storage_unavailable(_request: Request, error: StorageConfigError) -> JSONResponse:
    """S3 fails closed (app/services/storage.py): the request is refused with 503 and nothing
    is saved (the request's transaction is never committed). The missing variables go to
    the log, not to the user; a robot callback gets 503 and may retry."""
    log.error("file storage refused: %s", error)
    return JSONResponse(status_code=503, content={"detail": STORAGE_UNAVAILABLE})


app.add_exception_handler(CodedError, coded_error_handler)  # type: ignore[arg-type]
audit_refusals(app)     # a signed-in user's 403 is an access.denied row (api/audit_denied.py)
_generate_openapi = app.openapi
app.openapi = _openapi  # type: ignore[method-assign]
# Endpoints without a Keycloak token (robot callbacks, the tab beacon): cap the body before
# it is parsed, so an anonymous caller cannot send an unbounded upload.
app.add_middleware(BodyCapMiddleware)
# Rule 9: an uncaught exception is a 500 with an Arabic message and a request id, never a trace.
app.add_middleware(InternalErrorMiddleware)
# Every router under /api/v1 (the contract) and at its old path as a hidden, deprecated
# alias for one release (api/versioning.py). Same handlers, same dependencies.
mount(app, [admin_router, admin_robots_router, admin_triggers_router, cases_router,
            robots_router, tasks_router, stream_router, robot_callbacks, branches_router,
            dashboard_router, admin_robot_clients_router, batch_router,
            admin_case_settings_router, tasks_masar_router, violations_router,
            system_router, rpa_console_router,
            core_router,
            intake_router, imports_router])
app.add_middleware(DeprecatedAliasMiddleware, routes_of=lambda: alias_patterns(app))
# A request id for every request, its log fields and one access line; outside the 500
# handler so both share the id (api/request_context.py).
app.add_middleware(RequestContextMiddleware)
# The web app (web/) calls the API from the browser; lists return X-Total-Count.
app.add_middleware(
    CORSMiddleware,
    allow_origins=web_origins(),
    allow_methods=["*"], allow_headers=["*"],
    expose_headers=[TOTAL_HEADER, NEXT_CURSOR_HEADER, "Deprecation", "Link", "Retry-After",
                    "X-Request-ID"],
)
