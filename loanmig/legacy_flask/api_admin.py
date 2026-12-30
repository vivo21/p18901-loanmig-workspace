from __future__ import annotations

from flask import Blueprint, jsonify, request

from .auth import admin_required, hash_pin
from .database import SessionLocal
from .errors import ApiError
from .models import Reader

admin_bp = Blueprint("legacy_admin", __name__)
READER_TYPES = {"student", "faculty", "staff", "public"}


@admin_bp.post("/api/admin/readers/import")
@admin_required
def import_readers():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("readers"), list):
        raise ApiError(422, "validation_error", "readers 必须是数组")
    rows = body["readers"]
    if not rows:
        raise ApiError(422, "validation_error", "readers 不能为空")
    db = SessionLocal()
    inserted = 0
    try:
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ApiError(422, "validation_error", f"第 {index + 1} 条不是对象")
            card_no = row.get("card_no")
            name = row.get("name")
            reader_type = row.get("reader_type")
            pin = row.get("pin")
            reader_id = row.get("id")
            if not isinstance(card_no, str) or not card_no:
                raise ApiError(422, "validation_error", f"第 {index + 1} 条 card_no 非法")
            if not isinstance(name, str) or not name:
                raise ApiError(422, "validation_error", f"第 {index + 1} 条 name 非法")
            if reader_type not in READER_TYPES:
                raise ApiError(422, "validation_error", f"第 {index + 1} 条 reader_type 非法")
            if not isinstance(pin, str) or not pin:
                raise ApiError(422, "validation_error", f"第 {index + 1} 条 pin 非法")
            if reader_id is not None and (isinstance(reader_id, bool) or not isinstance(reader_id, int) or reader_id < 1):
                raise ApiError(422, "validation_error", f"第 {index + 1} 条 id 非法")
            if db.query(Reader).filter(Reader.card_no == card_no).first() is not None:
                raise ApiError(409, "duplicate_card_no", f"第 {index + 1} 条 card_no 已存在")
            db.add(
                Reader(
                    **({"id": reader_id} if reader_id is not None else {}),
                    card_no=card_no,
                    name=name,
                    reader_type=reader_type,
                    role="reader",
                    pin_hash=hash_pin(pin),
                )
            )
            # Legacy behavior: each row is committed independently.  A later
            # invalid row therefore leaves the earlier rows visible.
            db.commit()
            inserted += 1
        return jsonify({"batch_id": body.get("batch_id"), "inserted": inserted}), 201
    finally:
        db.close()
