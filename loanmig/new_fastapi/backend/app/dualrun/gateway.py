from __future__ import annotations

import json
import logging
from typing import Any

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware

from ..auth import actor_from_request
from ..config import self_base_url
from ..database import SessionLocal
from ..errors import ApiError, error_payload
from ..models import DualRunDiff, RuntimeSwitch
from .client import LegacyClient, signed_actor_headers

CONTRACT_PREFIXES = ("/api/books", "/api/readers", "/api/loans")
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "content-encoding",
}


def differences(left: Any, right: Any, path: str = "$") -> list[dict]:
    """Initial scaffold: only status parity is wired; payload diff lands later."""
    return []


def _safe_headers(response: httpx.Response) -> dict[str, str]:
    return {
        key: value
        for key, value in response.headers.items()
        if key.lower() not in HOP_BY_HOP
    }


class GatewayMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if request.headers.get("X-Loanmig-Mirror") == "1" or not path.startswith(
            CONTRACT_PREFIXES
        ):
            return await call_next(request)

        body = await request.body()
        mode = self._mode()
        actor = self._actor(request)
        request_id = getattr(request.state, "request_id", None)
        legacy = LegacyClient()

        if mode == "new":
            response = await call_next(request)
            response.headers["X-Loanmig-Backend"] = "new"
            if request.method in WRITE_METHODS and response.status_code < 400 and actor:
                mirror = await legacy.request(
                    request.method,
                    path,
                    query=request.url.query,
                    content=body,
                    actor=actor,
                    request_id=request_id,
                )
                response.headers["X-Loanmig-Mirror-Status"] = str(mirror.status_code)
            return response

        if mode == "legacy":
            upstream = await legacy.request(
                request.method,
                path,
                query=request.url.query,
                content=body,
                actor=actor,
                cookie=request.headers.get("cookie"),
                request_id=request_id,
            )
            headers = _safe_headers(upstream)
            headers["X-Loanmig-Backend"] = "legacy"
            if request.method in WRITE_METHODS and upstream.status_code < 400:
                if actor is not None:
                    local = await self._loopback(request, body, actor, request_id)
                    headers["X-Loanmig-Mirror-Status"] = str(local.status_code)
                else:
                    headers["X-Loanmig-Mirror-Status"] = "skipped"
            return Response(
                content=upstream.content,
                status_code=upstream.status_code,
                headers=headers,
            )

        # dual mode: run the new implementation locally and the old service, compare all JSON.
        if actor is None:
            return JSONResponse(
                status_code=401,
                content=error_payload("session_required", "需要登录会话"),
                headers={"X-Loanmig-Backend": "dual"},
            )
        local = await self._loopback(request, body, actor, request_id)
        upstream = await legacy.request(
            request.method,
            path,
            query=request.url.query,
            content=body,
            actor=actor,
            request_id=request_id,
        )
        diffs: list[dict] = []
        if local.status_code != upstream.status_code:
            diffs.append(
                {
                    "path": "$status",
                    "legacy": upstream.status_code,
                    "new": local.status_code,
                }
            )
        try:
            left = upstream.json()
        except Exception:
            left = {"raw": upstream.text}
        try:
            right = local.json()
        except Exception:
            right = {"raw": local.text}
        diffs.extend(differences(left, right))
        if diffs:
            self._record_diff(request, request_id, upstream.status_code, local.status_code, diffs)

        headers = _safe_headers(local)
        headers["X-Loanmig-Backend"] = "dual"
        headers["X-Loanmig-Diff-Count"] = str(len(diffs))
        headers["X-Loanmig-Alert"] = "true" if diffs else "false"
        return Response(
            content=local.content,
            status_code=local.status_code,
            headers=headers,
        )

    @staticmethod
    def _mode() -> str:
        with SessionLocal() as db:
            row = db.get(RuntimeSwitch, 1)
            return row.mode if row is not None else "new"

    @staticmethod
    def _actor(request: Request) -> dict | None:
        try:
            with SessionLocal() as db:
                return actor_from_request(request, db)
        except ApiError:
            return None

    async def _loopback(
        self,
        request: Request,
        body: bytes,
        actor: dict,
        request_id: str | None,
    ) -> httpx.Response:
        headers = signed_actor_headers(actor)
        headers.update(
            {
                "Content-Type": request.headers.get("content-type", "application/json"),
                "X-Loanmig-Mirror": "1",
            }
        )
        if request_id:
            headers["X-Request-ID"] = request_id
        url = f"{self_base_url()}{request.url.path}"
        if request.url.query:
            url += f"?{request.url.query}"
        async with httpx.AsyncClient(timeout=120.0) as client:
            return await client.request(request.method, url, content=body, headers=headers)

    @staticmethod
    def _record_diff(
        request: Request,
        request_id: str | None,
        legacy_status: int,
        new_status: int,
        diffs: list[dict],
    ) -> None:
        with SessionLocal() as db:
            db.add(
                DualRunDiff(
                    request_id=request_id,
                    method=request.method,
                    path=request.url.path,
                    legacy_status=legacy_status,
                    new_status=new_status,
                    differences=diffs,
                )
            )
            db.commit()
        logging.getLogger("loanmig.alert").error(
            "ALERT dualrun diff request_id=%s method=%s path=%s legacy_status=%s new_status=%s diff_count=%s first=%s",
            request_id,
            request.method,
            request.url.path,
            legacy_status,
            new_status,
            len(diffs),
            json.dumps(diffs[0], ensure_ascii=False),
        )
