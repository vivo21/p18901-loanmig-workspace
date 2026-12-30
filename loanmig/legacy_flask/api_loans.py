from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, g, jsonify, request
from sqlalchemy import and_, or_

from . import rules
from .auth import login_required
from .config import today
from .database import SessionLocal, session_scope
from .errors import ApiError
from .models import Book, Loan, Reader
from .pagination import page_args, page_payload, parse_positive_int
from .serializers import loan_dict

loans_bp = Blueprint("legacy_loans", __name__)
LOAN_STATUSES = {"active", "returned", "reserved"}


def _required_int(body: dict, name: str) -> int:
    value = body.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ApiError(422, "validation_error", f"{name} 必须是正整数")
    return value


def _optional_reader_id() -> int | None:
    raw = request.args.get("reader_id")
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ApiError(422, "validation_error", "reader_id 必须是整数")
    if value < 1:
        raise ApiError(422, "validation_error", "reader_id 超出允许范围")
    return value


def _queue_position(db, loan: Loan) -> int | None:
    if loan.status != "reserved" or loan.reserved_at is None:
        return None
    return db.query(Loan).filter(
        Loan.book_id == loan.book_id,
        Loan.status == "reserved",
        or_(
            Loan.reserved_at < loan.reserved_at,
            and_(Loan.reserved_at == loan.reserved_at, Loan.id <= loan.id),
        ),
    ).count()


def _loan_payload(db, loan: Loan) -> dict:
    book = db.get(Book, loan.book_id)
    reader = db.get(Reader, loan.reader_id)
    if book is None or reader is None:
        raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
    return loan_dict(loan, book, reader, _queue_position(db, loan))


def _permission(actor: dict, loan: Loan) -> None:
    if actor["role"] != "admin" and actor["reader_id"] != loan.reader_id:
        raise ApiError(403, "forbidden", "当前身份无权处理该借阅")


@loans_bp.get("/api/loans/<int:loan_id>")
@login_required
def get_loan(loan_id: int):
    db = SessionLocal()
    try:
        loan = db.get(Loan, loan_id)
        if loan is None:
            raise ApiError(404, "not_found", "借阅记录不存在")
        _permission(g.actor, loan)
        return jsonify(_loan_payload(db, loan))
    finally:
        db.close()


@loans_bp.get("/api/loans")
@login_required
def list_loans():
    page, page_size = page_args()
    status = (request.args.get("status") or "").strip()
    if status and status not in LOAN_STATUSES:
        raise ApiError(422, "validation_error", "未知的借阅状态")
    requested_reader = _optional_reader_id()
    actor = g.actor
    if actor["role"] != "admin":
        if requested_reader is not None and requested_reader != actor["reader_id"]:
            raise ApiError(403, "forbidden", "当前身份无权查看该读者")
        requested_reader = actor["reader_id"]
    db = SessionLocal()
    try:
        query = db.query(Loan)
        if requested_reader is not None:
            query = query.filter(Loan.reader_id == requested_reader)
        if status:
            query = query.filter(Loan.status == status)
        total = query.count()
        rows = query.order_by(Loan.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return jsonify(
            page_payload([_loan_payload(db, loan) for loan in rows], total, page, page_size)
        )
    finally:
        db.close()


@loans_bp.post("/api/loans")
@login_required
def create_loan():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(422, "validation_error", "请求体必须是 JSON 对象")
    book_id = _required_int(body, "book_id")
    raw_reader = body.get("reader_id")
    if raw_reader is None:
        reader_id = g.actor["reader_id"]
    else:
        reader_id = _required_int(body, "reader_id")
    if g.actor["role"] != "admin" and reader_id != g.actor["reader_id"]:
        raise ApiError(403, "forbidden", "当前身份无权为该读者借阅")
    with session_scope() as db:
        book = db.query(Book).filter(Book.id == book_id).with_for_update().one_or_none()
        if book is None:
            raise ApiError(404, "not_found", "图书不存在")
        reader = db.query(Reader).filter(Reader.id == reader_id).with_for_update().one_or_none()
        if reader is None:
            raise ApiError(404, "not_found", "读者不存在")
        policy = rules.policy_for(reader.reader_type, book.category)
        current = db.query(Loan).filter(
            Loan.reader_id == reader_id, Loan.status.in_(["active", "reserved"])
        ).count()
        if current >= policy["max_loans"]:
            raise ApiError(409, "loan_limit_reached", "读者借阅或预约数量已达上限")
        duplicate = db.query(Loan).filter(
            Loan.reader_id == reader_id,
            Loan.book_id == book_id,
            Loan.status.in_(["active", "reserved"]),
        ).one_or_none()
        if duplicate is not None:
            raise ApiError(409, "duplicate_loan", "同一读者不能重复持有或预约同一本书")
        if book.available_copies > 0:
            loan = Loan(
                book_id=book_id,
                reader_id=reader_id,
                status="active",
                borrowed_at=today(),
                due_at=today() + timedelta(days=policy["loan_days"]),
                returned_at=None,
                reserved_at=None,
                renewed_count=0,
                fine_cents=0,
            )
            book.available_copies -= 1
        else:
            loan = Loan(
                book_id=book_id,
                reader_id=reader_id,
                status="reserved",
                borrowed_at=None,
                due_at=None,
                returned_at=None,
                reserved_at=today(),
                renewed_count=0,
                fine_cents=0,
            )
        db.add(loan)
        db.flush()
        payload = _loan_payload(db, loan)
    return jsonify(payload), 201


@loans_bp.post("/api/loans/<int:loan_id>/renew")
@login_required
def renew_loan(loan_id: int):
    with session_scope() as db:
        loan = db.query(Loan).filter(Loan.id == loan_id).with_for_update().one_or_none()
        if loan is None:
            raise ApiError(404, "not_found", "借阅记录不存在")
        _permission(g.actor, loan)
        if loan.status != "active":
            raise ApiError(409, "invalid_transition", "只有借阅中的记录可以续借")
        book = db.get(Book, loan.book_id)
        reader = db.get(Reader, loan.reader_id)
        if book is None or reader is None:
            raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
        evaluation = rules.evaluation_for(
            reader_type=reader.reader_type,
            category=book.category,
            borrowed_at=loan.borrowed_at,
            due_at=loan.due_at,
            returned_at=None,
            renewed_count=loan.renewed_count,
            status=loan.status,
            today=today(),
        )
        if evaluation["overdue_days"] > 0:
            raise ApiError(409, "overdue_renew_forbidden", "逾期借阅不能续借")
        if loan.renewed_count >= evaluation["renew_limit"]:
            raise ApiError(409, "renew_limit_exceeded", "续借次数已达上限")
        loan.renewed_count += 1
        loan.due_at = loan.due_at + timedelta(days=evaluation["loan_days"])
        db.flush()
        payload = _loan_payload(db, loan)
    return jsonify(payload)


@loans_bp.post("/api/loans/<int:loan_id>/return")
@login_required
def return_loan(loan_id: int):
    with session_scope() as db:
        loan = db.query(Loan).filter(Loan.id == loan_id).with_for_update().one_or_none()
        if loan is None:
            raise ApiError(404, "not_found", "借阅记录不存在")
        _permission(g.actor, loan)
        if loan.status != "active":
            raise ApiError(409, "invalid_transition", "只有借阅中的记录可以归还")
        book = db.get(Book, loan.book_id)
        reader = db.get(Reader, loan.reader_id)
        if book is None or reader is None:
            raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
        evaluation = rules.evaluation_for(
            reader_type=reader.reader_type,
            category=book.category,
            borrowed_at=loan.borrowed_at,
            due_at=loan.due_at,
            returned_at=today(),
            renewed_count=loan.renewed_count,
            status="returned",
            today=today(),
        )
        loan.status = "returned"
        loan.returned_at = today()
        loan.fine_cents = evaluation["fine_cents"]
        promoted_id = None
        reservation = (
            db.query(Loan)
            .filter(Loan.book_id == book.id, Loan.status == "reserved")
            .order_by(Loan.reserved_at.asc(), Loan.id.asc())
            .with_for_update()
            .first()
        )
        if reservation is not None:
            res_reader = db.get(Reader, reservation.reader_id)
            if res_reader is None:
                raise ApiError(409, "invalid_transition", "预约读者数据不完整")
            res_policy = rules.policy_for(res_reader.reader_type, book.category)
            reservation.status = "active"
            reservation.borrowed_at = today()
            reservation.due_at = today() + timedelta(days=res_policy["loan_days"])
            reservation.returned_at = None
            reservation.renewed_count = 0
            reservation.fine_cents = 0
            promoted_id = reservation.id
        else:
            book.available_copies = min(book.total_copies, book.available_copies + 1)
        db.flush()
        returned_payload = _loan_payload(db, loan)
    return jsonify({"loan": returned_payload, "promoted_loan_id": promoted_id})
