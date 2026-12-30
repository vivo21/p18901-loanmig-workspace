from __future__ import annotations

import logging
import re
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import admin, auth, books, loans
from .config import alert_log_file, log_file
from .database import init_db
from .dualrun.gateway import GatewayMiddleware
from .errors import error_payload, install_error_handlers


def configure_logging() -> None:
    root = logging.getLogger("loanmig")
    root.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    if not root.handlers:
        file_handler = logging.FileHandler(log_file(), encoding="utf-8")
        file_handler.setFormatter(formatter)
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        root.addHandler(file_handler)
        root.addHandler(stream_handler)
    alert = logging.getLogger("loanmig.alert")
    alert.setLevel(logging.INFO)
    if not alert.handlers:
        alert_handler = logging.FileHandler(alert_log_file(), encoding="utf-8")
        alert_handler.setFormatter(formatter)
        alert.addHandler(alert_handler)
        alert.propagate = False


def create_app() -> FastAPI:
    configure_logging()
    init_db()
    app = FastAPI(
        title="LoanMig FastAPI",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
    )
    install_error_handlers(app)
    app.add_middleware(GatewayMiddleware)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        # Initial scaffold: request ids and structured request logging are wired later.
        return await call_next(request)

    app.include_router(auth.router)
    app.include_router(books.router)
    app.include_router(loans.router)
    app.include_router(admin.router)

    @app.get("/health")
    def health(request: Request):
        from sqlalchemy import text

        from .database import SessionLocal

        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {
            "status": "ok",
            "service": "loanmig-new",
            "database": "ok",
            "contract_version": "1",
            "request_id": getattr(request.state, "request_id", None),
        }

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.exists():
        from fastapi.staticfiles import StaticFiles

        app.mount("/ui", StaticFiles(directory=str(dist), html=True), name="ui")
    return app


app = create_app()
