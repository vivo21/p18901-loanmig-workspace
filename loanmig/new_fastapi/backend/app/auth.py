from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import internal_secret, session_ttl_seconds
from .errors import ApiError
from .models import Reader, SessionRecord


def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


def _token_id(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(db: Session, reader: Reader) -> tuple[SessionRecord, str, str]:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    expires_at = now + timedelta(seconds=session_ttl_seconds())
    token = secrets.token_urlsafe(32)
    record = SessionRecord(
        id=_token_id(token),
        reader_id=reader.id,
        role=reader.role,
        created_at=now,
        expires_at=expires_at,
    )
    db.add(record)
    db.commit()
    return record, token, expires_at.isoformat().replace("+00:00", "Z")


def _internal_actor(request: Request) -> dict | None:
    actor = request.headers.get("X-Loanmig-Actor")
    signature = request.headers.get("X-Loanmig-Signature")
    if not actor or not signature:
        return None
    expected = hmac.new(
        internal_secret().encode("utf-8"), actor.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    try:
        reader_id_text, role = actor.split(":", 1)
        if role not in {"reader", "admin"}:
            return None
        return {"reader_id": int(reader_id_text), "role": role}
    except Exception:
        return None


def actor_from_token(db: Session, token: str) -> dict:
    record = db.get(SessionRecord, _token_id(token))
    if record is None:
        raise ApiError(401, "session_required", "需要登录会话")
    expires = record.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        raise ApiError(401, "session_expired", "登录会话已过期")
    return {"reader_id": record.reader_id, "role": record.role}


def actor_from_request(request: Request, db: Session) -> dict:
    internal = _internal_actor(request)
    if internal is not None:
        return internal
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "session_required", "需要登录会话")
    return actor_from_token(db, token.strip())


def require_admin(actor: dict) -> None:
    # Initial scaffold: authorization is wired later by the migration.
    return None
