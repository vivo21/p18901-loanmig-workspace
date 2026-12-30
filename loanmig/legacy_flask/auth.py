from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request, session
from sqlalchemy.orm import Session

from .config import internal_secret, session_ttl_seconds, utcnow
from .database import SessionLocal
from .errors import ApiError
from .models import Reader, SessionRecord

auth_bp = Blueprint("legacy_auth", __name__)


def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


def create_session(db: Session, reader: Reader) -> tuple[SessionRecord, str]:
    expires_at = utcnow().replace(microsecond=0)
    from datetime import timedelta

    expires_at = expires_at + timedelta(seconds=session_ttl_seconds())
    record = SessionRecord(
        id=uuid.uuid4().hex,
        reader_id=reader.id,
        role=reader.role,
        created_at=utcnow(),
        expires_at=expires_at,
    )
    db.add(record)
    db.commit()
    return record, expires_at.isoformat().replace("+00:00", "Z")


def _internal_actor() -> dict | None:
    actor = request.headers.get("X-Loanmig-Actor")
    signature = request.headers.get("X-Loanmig-Signature")
    if not actor or not signature:
        return None
    expected = hmac.new(internal_secret().encode("utf-8"), actor.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    try:
        reader_id_text, role = actor.split(":", 1)
        if role not in {"reader", "admin"}:
            return None
        return {"reader_id": int(reader_id_text), "role": role}
    except Exception:
        return None


def current_actor() -> dict:
    internal = _internal_actor()
    if internal is not None:
        return internal
    sid = session.get("sid")
    if not sid:
        raise ApiError(401, "session_required", "需要登录会话")
    db = SessionLocal()
    try:
        record = db.get(SessionRecord, sid)
        if record is None:
            raise ApiError(401, "session_required", "需要登录会话")
        expires = record.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= utcnow():
            raise ApiError(401, "session_expired", "登录会话已过期")
        return {"reader_id": record.reader_id, "role": record.role}
    finally:
        db.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.actor = current_actor()
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        actor = current_actor()
        if actor["role"] != "admin":
            raise ApiError(403, "forbidden", "当前身份无权访问管理端")
        g.actor = actor
        return view(*args, **kwargs)

    return wrapped


@auth_bp.post("/api/session")
def login():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(422, "validation_error", "请求体必须是 JSON 对象")
    card_no = body.get("card_no")
    pin = body.get("pin")
    if not isinstance(card_no, str) or not isinstance(pin, str) or not card_no or not pin:
        raise ApiError(422, "validation_error", "card_no 与 pin 必填")
    db = SessionLocal()
    try:
        reader = db.query(Reader).filter(Reader.card_no == card_no).one_or_none()
        if reader is None or not hmac.compare_digest(reader.pin_hash, hash_pin(pin)):
            raise ApiError(401, "invalid_credentials", "借书证号或 PIN 不正确")
        record, expires_at = create_session(db, reader)
        session["sid"] = record.id
        return jsonify(
            {
                "reader": {
                    "id": reader.id,
                    "card_no": reader.card_no,
                    "name": reader.name,
                    "reader_type": reader.reader_type,
                    "role": reader.role,
                },
                "expires_at": expires_at,
            }
        )
    finally:
        db.close()
