from __future__ import annotations

import logging
import re
import time
import uuid

from flask import Flask, jsonify, request
from sqlalchemy import text

from .api_admin import admin_bp
from .api_books import books_bp
from .api_loans import loans_bp
from .auth import auth_bp
from .config import secret_key
from .database import SessionLocal, init_db
from .errors import install_error_handlers
from .pages import pages_bp


def create_app() -> Flask:
    init_db()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secret_key(),
        JSON_AS_ASCII=False,
        SESSION_COOKIE_NAME="loanmig_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.register_blueprint(auth_bp)
    app.register_blueprint(books_bp)
    app.register_blueprint(loans_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(pages_bp)
    install_error_handlers(app)

    @app.before_request
    def assign_request_id():
        supplied = request.headers.get("X-Request-ID", "")
        request.environ["loanmig.request_id"] = (
            supplied
            if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", supplied)
            else uuid.uuid4().hex
        )
        request.environ["loanmig.started"] = time.perf_counter()

    @app.after_request
    def log_request(response):
        request_id = request.environ.get("loanmig.request_id", "")
        elapsed = (time.perf_counter() - request.environ.get("loanmig.started", time.perf_counter())) * 1000
        response.headers["X-Request-ID"] = request_id
        app.logger.info(
            "request_id=%s method=%s path=%s status=%s backend=legacy elapsed_ms=%.1f",
            request_id,
            request.method,
            request.path,
            response.status_code,
            elapsed,
        )
        return response

    @app.get("/health")
    def health():
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            return jsonify(
                {
                    "status": "ok",
                    "service": "loanmig-legacy",
                    "database": "ok",
                    "contract_version": "1",
                }
            )
        finally:
            db.close()

    return app
