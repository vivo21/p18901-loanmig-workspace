from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    admin_headers,
    assert_error_envelope,
    db_connect,
    ensure_new_mode,
    legacy_client,
    new_client,
    new_token,
)

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def test_validation_404_405_error_structure_and_codes():
    ensure_new_mode()
    headers = admin_headers()
    old = legacy_client()
    new = new_client(new_token())
    try:
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM loans")
                loans_before = cur.fetchone()[0]
        cases = [
            ("get", "/api/books?category=nope", None, 422, "validation_error"),
            ("get", "/api/books/999999", None, 404, "not_found"),
            ("post", "/api/books", {}, 405, "method_not_allowed"),
            ("post", "/api/loans", {"book_id": "1"}, 422, "validation_error"),
            ("get", "/api/loans/999999", None, 404, "not_found"),
        ]
        for method, path, body, status, code in cases:
            old_response = old.request(method, path, json=body) if body is not None else old.request(method, path)
            new_response = new.request(method, path, headers=headers, json=body) if body is not None else new.request(method, path, headers=headers)
            assert old_response.status_code == status
            assert new_response.status_code == status, (path, new_response.text)
            old_error = old_response.json()
            new_error = new_response.json()
            assert_error_envelope(old_error)
            assert_error_envelope(new_error)
            assert new_error["error"]["code"] == old_error["error"]["code"] == code
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM loans")
                loans_after = cur.fetchone()[0]
        assert loans_after == loans_before
    finally:
        old.close()
        new.close()


def test_fine_cents_are_integers_and_dates_are_iso():
    ensure_new_mode()
    new = new_client(new_token())
    old = legacy_client()
    try:
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM loans WHERE status='active' AND due_at < DATE '2026-12-29' "
                    "AND id <= 50000 ORDER BY id LIMIT 1"
                )
                active_id = cur.fetchone()[0]
                cur.execute(
                    "SELECT id FROM loans WHERE status='returned' AND due_at < returned_at "
                    "AND id <= 50000 ORDER BY id LIMIT 1"
                )
                row = cur.fetchone()
                returned_id = row[0] if row else 1
        ids = [active_id, returned_id]
        for loan_id in ids:
            old_body = old.get(f"/api/loans/{loan_id}").json()
            response = new.get(f"/api/loans/{loan_id}")
            assert response.status_code == 200
            body = response.json()
            assert body == old_body
            assert type(body["fine_cents"]) is int and body["fine_cents"] > 0
            for key in ("borrowed_at", "due_at", "returned_at", "reserved_at"):
                if body[key] is not None:
                    assert DATE.match(body[key]), (loan_id, key, body[key])
    finally:
        new.close()
        old.close()
