from __future__ import annotations

from flask import request

from .errors import ApiError


def parse_positive_int(name: str, default: int, maximum: int | None = None) -> int:
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ApiError(422, "validation_error", f"{name} 必须是整数")
    if value < 1 or (maximum is not None and value > maximum):
        raise ApiError(422, "validation_error", f"{name} 超出允许范围")
    return value


def page_args() -> tuple[int, int]:
    return parse_positive_int("page", 1), parse_positive_int("page_size", 20, 100)


def page_payload(items: list, total: int, page: int, page_size: int) -> dict:
    pages = (total + page_size - 1) // page_size if total else 0
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": pages,
    }
