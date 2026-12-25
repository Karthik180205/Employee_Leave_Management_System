import logging
import hmac
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.config import CSRF_COOKIE_NAME, FRONTEND_ORIGINS, validate_settings
from backend.database import Base, engine
from backend.migrations.versions.v0002_enhancements import upgrade
from backend.migrations.versions.v0003_feedback import upgrade as upgrade_feedback
from backend.routes import (
    auth,
    calendar,
    chat,
    documents,
    employee,
    feedback,
    hr,
    manager,
    notifications,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    validate_settings()
    upgrade(engine, Base)
    upgrade_feedback(engine)
    yield


app = FastAPI(
    title="Employee Leave Management System",
    description="A learning-project leave request and approval API.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(employee.router, prefix="/api")
app.include_router(manager.router, prefix="/api")
app.include_router(hr.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(calendar.router, prefix="/api")
app.include_router(feedback.router, prefix="/api")


@app.middleware("http")
async def require_csrf_for_state_changes(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path not in {
        "/api/login",
        "/api/auth/login",
    }:
        cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
        header_token = request.headers.get("X-CSRF-Token", "")
        if not cookie_token or not header_token or not hmac.compare_digest(
            cookie_token,
            header_token,
        ):
            return JSONResponse(
                status_code=403,
                content={"detail": "The CSRF token is missing or invalid. Refresh and try again."},
            )
    return await call_next(request)


@app.exception_handler(SQLAlchemyError)
async def handle_database_error(_request: Request, error: SQLAlchemyError) -> JSONResponse:
    logger.exception("Database operation failed", exc_info=error)
    return JSONResponse(
        status_code=500,
        content={"detail": "A database error occurred. Please try again."},
    )


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
