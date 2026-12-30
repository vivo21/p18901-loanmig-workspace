"""Legacy loan rules.

This module is intentionally free of Flask/SQLAlchemy imports so the golden
case builder can treat the legacy policy as an independent oracle.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

READER_POLICIES = {
    "student": {
        "max_loans": 5,
        "loan_days": 14,
        "renew_limit": 2,
        "fine_per_day_cents": 50,
        "fine_cap_cents": 2000,
    },
    "faculty": {
        "max_loans": 10,
        "loan_days": 30,
        "renew_limit": 3,
        "fine_per_day_cents": 30,
        "fine_cap_cents": 3000,
    },
    "staff": {
        "max_loans": 7,
        "loan_days": 21,
        "renew_limit": 2,
        "fine_per_day_cents": 50,
        "fine_cap_cents": 2500,
    },
    "public": {
        "max_loans": 3,
        "loan_days": 7,
        "renew_limit": 1,
        "fine_per_day_cents": 100,
        "fine_cap_cents": 1500,
    },
}

CATEGORIES = {
    "literature": "文学",
    "history": "历史",
    "science": "科技",
    "art": "艺术",
    "economics": "经济",
    "education": "教育",
    "children": "儿童",
    "reference": "参考",
}


def _as_date(value: date | datetime | str | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def policy_for(reader_type: str, category: str) -> dict[str, int]:
    base = READER_POLICIES[reader_type]
    if category == "reference":
        loan_days = 3
        renew_limit = 0
    else:
        loan_days = base["loan_days"]
        renew_limit = base["renew_limit"]
    return {
        "max_loans": base["max_loans"],
        "loan_days": loan_days,
        "renew_limit": renew_limit,
        "fine_per_day_cents": base["fine_per_day_cents"],
        "fine_cap_cents": base["fine_cap_cents"],
    }


def due_date_for(borrowed_at: date | str, reader_type: str, category: str) -> date:
    borrowed = _as_date(borrowed_at)
    assert borrowed is not None
    return borrowed + timedelta(days=policy_for(reader_type, category)["loan_days"])


def overdue_days(due_at: date | str | None, observed_at: date | str | None) -> int:
    due = _as_date(due_at)
    observed = _as_date(observed_at)
    if due is None or observed is None:
        return 0
    return max(0, (observed - due).days)


def fine_cents(reader_type: str, overdue: int) -> int:
    policy = READER_POLICIES[reader_type]
    return min(max(0, overdue) * policy["fine_per_day_cents"], policy["fine_cap_cents"])


def evaluation_for(
    *,
    reader_type: str,
    category: str,
    borrowed_at: date | str | None,
    due_at: date | str | None,
    returned_at: date | str | None,
    renewed_count: int,
    status: str,
    today: date | str,
) -> dict[str, int | bool]:
    policy = policy_for(reader_type, category)
    if status == "returned":
        overdue = overdue_days(due_at, returned_at)
        fine = fine_cents(reader_type, overdue)
    elif status == "active":
        overdue = overdue_days(due_at, today)
        fine = fine_cents(reader_type, overdue)
    else:
        overdue = 0
        fine = 0
    can_renew = bool(
        status == "active"
        and renewed_count < policy["renew_limit"]
        and due_at is not None
        and _as_date(due_at) >= _as_date(today)
    )
    return {
        **policy,
        "overdue_days": overdue,
        "fine_cents": fine,
        "can_renew": can_renew,
    }


def reservation_order_key(reserved_at: date | str, loan_id: int) -> tuple[date, int]:
    reserved = _as_date(reserved_at)
    assert reserved is not None
    return reserved, loan_id
