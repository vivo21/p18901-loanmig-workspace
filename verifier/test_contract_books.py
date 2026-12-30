from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    assert_error_envelope,
    ensure_new_mode,
    legacy_client,
    new_client,
    new_token,
)


def test_book_list_and_pagination_contract_equals_legacy():
    ensure_new_mode()
    old = legacy_client()
    new = new_client(new_token())
    try:
        paths = [
            "/api/books?page=2&page_size=7",
            "/api/books?q=0001&category=literature&page=1&page_size=5",
        ]
        for path in paths:
            old_response = old.get(path)
            new_response = new.get(path)
            assert old_response.status_code == new_response.status_code == 200
            old_body = old_response.json()
            new_body = new_response.json()
            assert new_body == old_body
            assert set(new_body) == {"items", "page", "page_size", "total", "pages"}
            assert new_body["page_size"] == (7 if "page_size=7" in path else 5)
            for item in new_body["items"]:
                assert set(item) == {
                    "id",
                    "isbn",
                    "title",
                    "author",
                    "category",
                    "category_name",
                    "total_copies",
                    "available_copies",
                }
    finally:
        old.close()
        new.close()


def test_book_detail_contract_and_404():
    ensure_new_mode()
    old = legacy_client()
    new = new_client(new_token())
    try:
        for book_id in (1, 6000):
            old_body = old.get(f"/api/books/{book_id}").json()
            response = new.get(f"/api/books/{book_id}")
            assert response.status_code == 200
            body = response.json()
            assert body == old_body
            assert set(body) == {
                "id",
                "isbn",
                "title",
                "author",
                "category",
                "category_name",
                "total_copies",
                "available_copies",
                "publisher",
                "published_year",
                "description",
            }
        missing = new.get("/api/books/999999")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "not_found"
        assert_error_envelope(missing.json())
        assert missing.json() == old.get("/api/books/999999").json()
    finally:
        old.close()
        new.close()
