from __future__ import annotations

from flask import Blueprint, g, jsonify, request
from sqlalchemy import or_

from . import rules
from .auth import login_required
from .database import SessionLocal
from .errors import ApiError
from .models import Book, Loan, Reader
from .pagination import page_args, page_payload
from .serializers import book_detail_dict, book_dict, reader_dict

books_bp = Blueprint("legacy_books", __name__)


def _like_term(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@books_bp.get("/api/books")
@login_required
def list_books():
    page, page_size = page_args()
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    if category and category not in rules.CATEGORIES:
        raise ApiError(422, "validation_error", "未知的馆藏分类")
    db = SessionLocal()
    try:
        query = db.query(Book)
        if q:
            term = f"%{_like_term(q)}%"
            query = query.filter(
                or_(
                    Book.title.ilike(term, escape="\\"),
                    Book.author.ilike(term, escape="\\"),
                    Book.isbn.ilike(term, escape="\\"),
                )
            )
        if category:
            query = query.filter(Book.category == category)
        total = query.count()
        rows = query.order_by(Book.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return jsonify(page_payload([book_dict(book) for book in rows], total, page, page_size))
    finally:
        db.close()


@books_bp.get("/api/books/<int:book_id>")
@login_required
def get_book(book_id: int):
    db = SessionLocal()
    try:
        book = db.get(Book, book_id)
        if book is None:
            raise ApiError(404, "not_found", "图书不存在")
        return jsonify(book_detail_dict(book))
    finally:
        db.close()


@books_bp.get("/api/readers/<int:reader_id>")
@login_required
def get_reader(reader_id: int):
    actor = g.actor
    if actor["role"] != "admin" and actor["reader_id"] != reader_id:
        raise ApiError(403, "forbidden", "当前身份无权查看该读者")
    db = SessionLocal()
    try:
        reader = db.get(Reader, reader_id)
        if reader is None:
            raise ApiError(404, "not_found", "读者不存在")
        active = db.query(Loan).filter(Loan.reader_id == reader_id, Loan.status == "active").count()
        reserved = db.query(Loan).filter(Loan.reader_id == reader_id, Loan.status == "reserved").count()
        return jsonify(reader_dict(reader, active, reserved))
    finally:
        db.close()
