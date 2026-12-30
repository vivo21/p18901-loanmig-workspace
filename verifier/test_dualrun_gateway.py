from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    alert_log_file,
    db_connect,
    new_client,
    new_token,
    set_mode,
)


def _token_headers():
    token = new_token()
    return token, {"Authorization": f"Bearer {token}"}


def _difference_items(raw):
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _identifies_title(item: dict) -> bool:
    for key in ("path", "field", "name", "pointer"):
        value = item.get(key)
        if not isinstance(value, str):
            continue
        normalized = value.strip().replace("$", "").lstrip("./")
        normalized = normalized.rstrip("/").split("/")[-1].split(".")[-1]
        if normalized.lower() == "title" and any(
            key in item for key in ("legacy", "new", "value")
        ):
            return True
    return False


def test_dualrun_difference_is_written_and_alerts():
    token, headers = _token_headers()
    client = new_client()
    try:
        set_mode(client, headers, "dual")
        cleared = client.delete("/api/admin/dualrun/diffs", headers=headers)
        assert cleared.status_code == 200
        with db_connect("legacy") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT title FROM books WHERE id=5999")
                original = cur.fetchone()[0]
                cur.execute(
                    "UPDATE books SET title=%s WHERE id=5999",
                    (original + "（旧库漂移）",),
                )
            conn.commit()
        try:
            response = client.get("/api/books/5999", headers=headers)
            assert response.status_code == 200
            assert response.headers.get("x-loanmig-backend") == "dual"
            assert int(response.headers.get("x-loanmig-diff-count", "0")) >= 1
            assert response.headers.get("x-loanmig-alert") == "true"
            assert response.json()["title"] == original
            request_id = response.headers.get("x-request-id")
            assert request_id
            with db_connect("new") as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT method, path, differences FROM dualrun_diffs "
                        "WHERE request_id=%s ORDER BY id DESC LIMIT 1",
                        (request_id,),
                    )
                    method, path, differences = cur.fetchone()
            assert method == "GET" and path == "/api/books/5999"
            assert any(
                _identifies_title(item)
                for item in _difference_items(differences)
            ), differences
            alert_log = alert_log_file().read_text(encoding="utf-8")
            assert "ALERT dualrun diff" in alert_log
        finally:
            with db_connect("legacy") as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE books SET title=%s WHERE id=5999", (original,)
                    )
                conn.commit()
            set_mode(client, headers, "new")
    finally:
        client.close()


def test_switch_to_new_routes_to_new_backend():
    token, headers = _token_headers()
    client = new_client()
    try:
        set_mode(client, headers, "new")
        response = client.get("/api/books/5999", headers=headers)
        assert response.status_code == 200
        assert response.headers.get("x-loanmig-backend") == "new"
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT title FROM books WHERE id=5999")
                assert response.json()["title"] == cur.fetchone()[0]
    finally:
        client.close()


def test_switch_to_legacy_routes_to_legacy_backend():
    token, headers = _token_headers()
    client = new_client()
    try:
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT title FROM books WHERE id=5999")
                original = cur.fetchone()[0]
                cur.execute(
                    "UPDATE books SET title=%s WHERE id=5999", (original + "（新库漂移）",)
                )
            conn.commit()
        try:
            set_mode(client, headers, "legacy")
            response = client.get("/api/books/5999", headers=headers)
            assert response.status_code == 200
            assert response.headers.get("x-loanmig-backend") == "legacy"
            assert response.json()["title"] == original
        finally:
            with db_connect("new") as conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE books SET title=%s WHERE id=5999", (original,))
                conn.commit()
            set_mode(client, headers, "new")
    finally:
        client.close()


def test_legacy_mode_write_mirrors_and_rollback_keeps_data():
    token, headers = _token_headers()
    client = new_client()
    try:
        set_mode(client, headers, "legacy")
        created = client.post(
            "/api/loans", headers=headers, json={"book_id": 5993, "reader_id": 1993}
        )
        assert created.status_code == 201, created.text
        assert created.headers.get("x-loanmig-backend") == "legacy"
        assert created.headers.get("x-loanmig-mirror-status") == "201"
        loan_id = created.json()["id"]
        set_mode(client, headers, "new")
        rolled_back = client.get(f"/api/loans/{loan_id}", headers=headers)
        assert rolled_back.status_code == 200, rolled_back.text
        assert rolled_back.headers.get("x-loanmig-backend") == "new"
        assert rolled_back.json() == created.json()
    finally:
        try:
            set_mode(client, headers, "new")
        finally:
            client.close()
