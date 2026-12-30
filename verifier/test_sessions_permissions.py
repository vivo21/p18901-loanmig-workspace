from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    admin_headers,
    assert_error_envelope,
    db_connect,
    legacy_client,
    new_client,
    new_token,
    reader_headers,
)


def test_legacy_cookie_session_can_read():
    client = legacy_client("C0002", "reader123")
    try:
        assert any(cookie.name == "loanmig_session" for cookie in client.cookies.jar)
        assert client.get("/api/books?page=1&page_size=2").status_code == 200
        assert client.get("/api/loans?page=1&page_size=2").status_code == 200
        assert client.get("/api/readers/2").status_code == 200
    finally:
        client.close()


def test_new_bearer_token_is_accepted():
    headers = reader_headers()
    client = new_client()
    try:
        assert client.get("/api/books?page=1&page_size=2", headers=headers).status_code == 200
        assert client.get("/api/loans?page=1&page_size=2", headers=headers).status_code == 200
        assert client.get("/api/readers/2", headers=headers).status_code == 200
        unauthorized = client.get("/api/books")
        assert unauthorized.status_code == 401
        assert unauthorized.json()["error"]["code"] == "session_required"
    finally:
        client.close()


def test_expired_session_returns_401():
    token = new_token("C0002", "reader123")
    client = new_client(token)
    try:
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE sessions SET expires_at = now() - interval '1 hour' "
                    "WHERE reader_id=2"
                )
            conn.commit()
        response = client.get("/api/books")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "session_expired"
    finally:
        client.close()


def test_regular_reader_cannot_use_admin_endpoints():
    headers = reader_headers()
    client = new_client()
    try:
        for method, path, body in (
            ("post", "/api/admin/switch", {"mode": "new"}),
            ("get", "/api/admin/switch", None),
            ("get", "/api/admin/dualrun/diffs", None),
            ("delete", "/api/admin/dualrun/diffs", None),
            (
                "post",
                "/api/admin/readers/import",
                {
                    "batch_id": "forbidden-batch",
                    "readers": [
                        {
                            "card_no": "T-FORBIDDEN-1",
                            "name": "无权读者",
                            "reader_type": "student",
                            "pin": "reader123",
                        }
                    ],
                },
            ),
        ):
            response = (
                client.request(method, path, headers=headers, json=body)
                if body is not None
                else client.request(method, path, headers=headers)
            )
            assert response.status_code == 403, (path, response.text)
            assert response.json()["error"]["code"] == "forbidden"
        admin = admin_headers()
        assert client.get("/api/admin/switch", headers=admin).status_code == 200
    finally:
        client.close()


def test_error_envelope_is_consistent_across_statuses():
    admin = admin_headers()
    regular = reader_headers()
    client = new_client()
    try:
        checks = [
            client.get("/api/books"),
            client.post("/api/admin/switch", headers=regular, json={"mode": "new"}),
            client.get("/api/books/999999", headers=admin),
            client.post("/api/books", headers=admin, json={}),
            client.post("/api/loans", headers=admin, json={"book_id": "bad"}),
        ]
        first = client.post(
            "/api/loans", headers=admin, json={"book_id": 5991, "reader_id": 1991}
        )
        assert first.status_code == 201
        checks.append(
            client.post(
                "/api/loans", headers=admin, json={"book_id": 5991, "reader_id": 1991}
            )
        )
        statuses = [response.status_code for response in checks]
        assert statuses == [401, 403, 404, 405, 422, 409], statuses
        for response in checks:
            assert_error_envelope(response.json())
    finally:
        client.close()
