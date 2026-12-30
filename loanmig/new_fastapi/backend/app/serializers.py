from __future__ import annotations

from datetime import date, datetime
from typing import Any

from .config import today
from .rules import CATEGORIES, evaluation_for, policy_for
from .models import Book, Loan, Reader


def iso(value: date | datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    return value.isoformat()


def book_dict(book: Book) -> dict[str, Any]:
    return {
        "id": book.id,
        "isbn": book.isbn,
        "title": book.title,
        "author": book.author,
        "category": book.category,
        "category_name": CATEGORIES.get(book.category, book.category),
        "total_copies": book.total_copies,
        "available": book.available_copies,
    }


def book_detail_dict(book: Book) -> dict[str, Any]:
    return {
        **book_dict(book),
        "publisher": book.publisher,
        "published_year": book.published_year,
        "description": book.description,
    }


def reader_dict(reader: Reader, active_loans: int, reserved_loans: int) -> dict[str, Any]:
    policy = policy_for(reader.reader_type, "literature")
    return {
        "id": reader.id,
        "card_no": reader.card_no,
        "name": reader.name,
        "reader_type": reader.reader_type,
        "role": reader.role,
        "max_loans": policy["max_loans"],
        "loan_days": policy["loan_days"],
        "renew_limit": policy["renew_limit"],
        "fine_per_day_cents": policy["fine_per_day_cents"],
        "fine_cap_cents": policy["fine_cap_cents"],
        "active_loan_count": active_loans,
        "reserved_loan_count": reserved_loans,
    }


def loan_dict(
    loan: Loan,
    book: Book,
    reader: Reader,
    queue_position: int | None = None,
) -> dict[str, Any]:
    evaluation = evaluation_for(
        reader_type=reader.reader_type,
        category=book.category,
        borrowed_at=loan.borrowed_at,
        due_at=loan.due_at,
        returned_at=loan.returned_at,
        renewed_count=loan.renewed_count,
        status=loan.status,
        today=today(),
    )
    return {
        "id": loan.id,
        "book_id": loan.book_id,
        "reader_id": loan.reader_id,
        "book_title": book.title,
        "reader_name": reader.name,
        "status": loan.status,
        "borrowed_at": iso(loan.borrowed_at),
        "due_at": iso(loan.due_at),
        "returned_at": iso(loan.returned_at),
        "reserved_at": iso(loan.reserved_at),
        "renewed_count": loan.renewed_count,
        "fine_cents": evaluation["fine_cents"],
        "queue_position": queue_position if loan.status == "reserved" else None,
    }
