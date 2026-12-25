"""FastAPI entrypoint for LexGuard AI — Day 1 Foundation.

Prepared by Mohd Mehtab Alam.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import audits, auth, chat, citations, documents, evaluation, policy, report
from app.config import get_settings, validate_security_config
from app.db import get_engine, get_session_factory, init_db
from app.legal.sources import seed_legal_sources


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_security_config()
    init_db()
    db = get_session_factory()()
    try:
        seed_legal_sources(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    validate_security_config(settings)
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Citation-Grounded Legal & Policy Intelligence System — Built by Mohd Mehtab Alam.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.path.startswith(("/auth", "/documents", "/audits", "/citations")):
            response.headers.setdefault("Cache-Control", "private, no-store")
        return response

    @app.get("/health", tags=["system"])
    def health():
        db_ok = False
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        return {
            "status": "ok" if db_ok else "degraded",
            "app": settings.app_name,
            "version": settings.app_version,
            "author": settings.author,
            "database": "ok" if db_ok else "error",
            "environment": settings.app_env,
        }

    app.include_router(auth.router)
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(audits.router)
    app.include_router(report.router)
    app.include_router(citations.router)
    app.include_router(policy.router)
    app.include_router(evaluation.router)
    return app


app = create_app()
