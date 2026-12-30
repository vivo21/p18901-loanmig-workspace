from __future__ import annotations

from flask import Blueprint, render_template_string

from . import rules
from .database import SessionLocal
from .models import Book
from .serializers import book_dict
from .templates import BOOK, BOOKS, PAGE

pages_bp = Blueprint("legacy_pages", __name__)


@pages_bp.get("/")
def index():
    db = SessionLocal()
    try:
        total = db.query(Book).count()
        rows = db.query(Book).order_by(Book.id.asc()).limit(20).all()
        books = []
        for book in rows:
            item = book_dict(book)
            books.append(
                {
                    **item,
                    "category_name": rules.CATEGORIES.get(book.category, book.category),
                }
            )
        content = render_template_string(BOOKS, books=books, total=total)
        return render_template_string(PAGE, title="云栖图书馆 · 旧借阅台", content=content)
    finally:
        db.close()


@pages_bp.get("/books/<int:book_id>")
def book_page(book_id: int):
    db = SessionLocal()
    try:
        book = db.get(Book, book_id)
        if book is None:
            return "图书不存在", 404
        item = {
            **book_dict(book),
            "publisher": book.publisher,
            "published_year": book.published_year,
            "description": book.description,
            "category_name": rules.CATEGORIES.get(book.category, book.category),
        }
        content = render_template_string(BOOK, book=item)
        return render_template_string(PAGE, title=book.title, content=content)
    finally:
        db.close()
