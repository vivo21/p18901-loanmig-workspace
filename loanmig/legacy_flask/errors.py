from __future__ import annotations

from flask import Flask, jsonify, request


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


def error_payload(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def error_response(status: int, code: str, message: str, details: dict | None = None):
    return jsonify(error_payload(code, message, details)), status


def install_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError):
        return error_response(exc.status, exc.code, exc.message, exc.details)

    @app.errorhandler(404)
    def handle_404(_exc):
        if request.path.startswith("/api/"):
            return error_response(404, "not_found", "资源不存在")
        return "页面不存在", 404

    @app.errorhandler(405)
    def handle_405(_exc):
        if request.path.startswith("/api/"):
            return error_response(405, "method_not_allowed", "请求方法不允许")
        return "请求方法不允许", 405

    @app.errorhandler(Exception)
    def handle_generic(exc: Exception):
        if isinstance(exc, ApiError):
            return handle_api_error(exc)
        app.logger.exception("unhandled error")
        if request.path.startswith("/api/"):
            return error_response(500, "internal_error", "服务内部错误")
        return "服务内部错误", 500
