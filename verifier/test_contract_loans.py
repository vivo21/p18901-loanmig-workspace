from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    admin_headers,
    ensure_new_mode,
    legacy_client,
    new_client,
    new_token,
    set_mode,
)

LOAN_KEYS = {
    "id",
    "book_id",
    "reader_id",
    "book_title",
    "reader_name",
    "status",
    "borrowed_at",
    "due_at",
    "returned_at",
    "reserved_at",
    "renewed_count",
    "fine_cents",
    "queue_position",
}


def test_loan_get_and_list_contract_equals_legacy():
    ensure_new_mode()
    old = legacy_client()
    new = new_client(new_token())
    try:
        for loan_id in (1, 45001, 49001):
            old_body = old.get(f"/api/loans/{loan_id}").json()
            response = new.get(f"/api/loans/{loan_id}")
            assert response.status_code == 200
            body = response.json()
            assert body == old_body
            assert set(body) == LOAN_KEYS
            assert isinstance(body["fine_cents"], int)
            assert isinstance(body["renewed_count"], int)
            if body["queue_position"] is not None:
                assert isinstance(body["queue_position"], int)
        for path in (
            "/api/loans?page=2&page_size=5&status=returned",
            "/api/loans?page=1&page_size=2&reader_id=1",
        ):
            old_response = old.get(path)
            response = new.get(path)
            assert old_response.status_code == response.status_code == 200
            assert response.json() == old_response.json()
            assert set(response.json()) == {"items", "page", "page_size", "total", "pages"}
            for item in response.json()["items"]:
                assert set(item) == LOAN_KEYS
    finally:
        old.close()
        new.close()


def test_loan_create_201_fields_and_write_mirror():
    headers = admin_headers()
    client = new_client()
    old = legacy_client()
    try:
        set_mode(client, headers, "new")
        response = client.post(
            "/api/loans", headers=headers, json={"book_id": 5996, "reader_id": 1996}
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert set(body) == LOAN_KEYS
        assert body["status"] == "active"
        assert body["book_id"] == 5996 and body["reader_id"] == 1996
        assert body["borrowed_at"] == "2026-12-29"
        assert body["due_at"] == "2027-01-28"
        assert body["renewed_count"] == 0 and body["fine_cents"] == 0
        assert response.headers.get("x-loanmig-backend") == "new"
        assert response.headers.get("x-loanmig-mirror-status") == "201"
        mirrored = old.get(f"/api/loans/{body['id']}")
        assert mirrored.status_code == 200
        assert mirrored.json() == body
    finally:
        client.close()
        old.close()
