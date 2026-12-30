from __future__ import annotations

from fastapi import Query

from .errors import ApiError


def page_payload(items: list, total: int, page: int, page_size: int) -> dict:
    pages = (total + page_size - 1) // page_size if total else 0
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": pages,
    }


def page_args(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> tuple[int, int]:
    return page, page_size


def require_positive(value: int | None, name: str) -> int:
    if value is None or value < 1:
        raise ApiError(422, "validation_error", f"{name} 必须是正整数")
    return value
