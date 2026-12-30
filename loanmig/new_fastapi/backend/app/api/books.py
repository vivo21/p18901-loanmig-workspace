from __future__ import annotations

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, or_, select

from .. import rules
from ..auth import actor_from_request
from ..database import SessionLocal
from ..errors import ApiError
from ..models import Book, Loan, Reader
from ..pagination import page_payload
from ..serializers import book_detail_dict, book_dict, reader_dict

router = APIRouter()


def _like_term(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/api/books")
def list_books(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = "",
    category: str = "",
):
    with SessionLocal() as db:
        actor_from_request(request, db)
        q = q.strip()
        category = category.strip()
        if category and category not in rules.CATEGORIES:
            raise ApiError(422, "validation_error", "未知的馆藏分类")
        query = select(Book)
        if q:
            term = f"%{_like_term(q)}%"
            query = query.where(
                or_(
                    Book.title.ilike(term, escape="\\"),
                    Book.author.ilike(term, escape="\\"),
                    Book.isbn.ilike(term, escape="\\"),
                )
            )
        if category:
            query = query.where(Book.category == category)
        total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = (
            db.execute(
                query.order_by(Book.id.asc()).offset((page - 1) * page_size).limit(page_size)
            )
            .scalars()
            .all()
        )
        return page_payload([book_dict(book) for book in rows], int(total), page, page_size)


@router.get("/api/books/{book_id}")
def get_book(book_id: int, request: Request):
    with SessionLocal() as db:
        actor_from_request(request, db)
        book = db.get(Book, book_id)
        if book is None:
            raise ApiError(404, "not_found", "图书不存在")
        return book_detail_dict(book)


@router.get("/api/readers/{reader_id}")
def get_reader(reader_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        if actor["role"] != "admin" and actor["reader_id"] != reader_id:
            raise ApiError(403, "forbidden", "当前身份无权查看该读者")
        reader = db.get(Reader, reader_id)
        if reader is None:
            raise ApiError(404, "not_found", "读者不存在")
        active = db.execute(
            select(func.count())
            .select_from(Loan)
            .where(Loan.reader_id == reader_id, Loan.status == "active")
        ).scalar_one()
        reserved = db.execute(
            select(func.count())
            .select_from(Loan)
            .where(Loan.reader_id == reader_id, Loan.status == "reserved")
        ).scalar_one()
        return reader_dict(reader, int(active), int(reserved))
