from __future__ import annotations

import ast
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))


def _assert_pure_source(source: str) -> None:
    tree = ast.parse(source)
    forbidden_modules = {
        "sqlalchemy",
        "fastapi",
        "httpx",
        "requests",
        "psycopg2",
        "sqlite3",
        "socket",
        "urllib",
        "http",
    }
    forbidden_calls = {"open", "exec", "eval", "compile"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_modules, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                assert node.module.split(".")[0] not in forbidden_modules, node.module
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls, node.func.id
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr != "open", node.func.attr


def test_policy_tiers_and_reference_override():
    import app.domain.policies as policies

    expected = {
        "student": (5, 14, 2, 50, 2000),
        "faculty": (10, 30, 3, 30, 3000),
        "staff": (7, 21, 2, 50, 2500),
        "public": (3, 7, 1, 100, 1500),
    }
    for reader_type, values in expected.items():
        policy = policies.policy_for(reader_type, "literature")
        assert (
            policy["max_loans"],
            policy["loan_days"],
            policy["renew_limit"],
            policy["fine_per_day_cents"],
            policy["fine_cap_cents"],
        ) == values
        reference = policies.policy_for(reader_type, "reference")
        assert reference["loan_days"] == 3
        assert reference["renew_limit"] == 0
        assert reference["max_loans"] == values[0]
    assert policies.due_date_for("2026-12-29", "student", "history").isoformat() == "2027-01-12"
    assert policies.due_date_for("2026-12-29", "faculty", "reference").isoformat() == "2027-01-01"


def test_renew_limit_overdue_and_daily_fine_cap():
    import app.domain.fines as fines
    import app.domain.policies as policies

    base = dict(
        reader_type="student",
        category="history",
        borrowed_at="2026-12-01",
        due_at="2026-12-15",
        returned_at=None,
        renewed_count=0,
        status="active",
        today="2026-12-29",
    )
    overdue = policies.evaluation_for(**base)
    assert overdue["overdue_days"] == 14
    assert overdue["fine_cents"] == 14 * 50
    assert overdue["can_renew"] is False
    due_today = policies.evaluation_for(
        **{**base, "due_at": "2026-12-29", "today": "2026-12-29"}
    )
    assert due_today["overdue_days"] == 0 and due_today["can_renew"] is True
    at_limit = policies.evaluation_for(**{**base, "due_at": "2026-12-29", "renewed_count": 2})
    assert at_limit["can_renew"] is False
    reference = policies.evaluation_for(
        **{**base, "category": "reference", "due_at": "2026-12-29", "renewed_count": 0}
    )
    assert reference["can_renew"] is False
    for reader_type, rate, cap in (
        ("student", 50, 2000),
        ("faculty", 30, 3000),
        ("staff", 50, 2500),
        ("public", 100, 1500),
    ):
        assert fines.fine_cents(reader_type, 1) == rate
        assert fines.fine_cents(reader_type, 100000) == cap
        assert fines.fine_cents(reader_type, -5) == 0
    returned = policies.evaluation_for(
        **{**base, "status": "returned", "returned_at": "2026-12-29"}
    )
    assert returned["overdue_days"] == 14 and returned["fine_cents"] == 700
    reserved = policies.evaluation_for(
        **{**base, "status": "reserved", "due_at": None, "borrowed_at": None}
    )
    assert reserved["fine_cents"] == 0 and reserved["overdue_days"] == 0


def test_reservation_order_and_pure_modules_have_no_io():
    import app.domain.fines as fines
    import app.domain.policies as policies
    import app.domain.reservations as reservations

    assert reservations.reservation_order_key("2026-12-28", 9) < reservations.reservation_order_key(
        "2026-12-29", 1
    )
    assert reservations.reservation_order_key("2026-12-29", 1) < reservations.reservation_order_key(
        "2026-12-29", 2
    )
    for module in (policies, fines, reservations):
        source = Path(module.__file__).read_text(encoding="utf-8")
        _assert_pure_source(source)
    _assert_pure_source(
        '"""Pure module: no SQLAlchemy or fastapi IO here."""\n'
        "# requests_count is a pure helper name, not an import.\n"
        "def requests_count(items):\n"
        "    return len(items)\n"
    )
    with patch("builtins.open", side_effect=AssertionError("pure rule touched open()")):
        result = policies.evaluation_for(
            reader_type="public",
            category="children",
            borrowed_at="2026-12-29",
            due_at="2027-01-05",
            returned_at=None,
            renewed_count=0,
            status="active",
            today="2026-12-29",
        )
        assert result["fine_cents"] == 0
