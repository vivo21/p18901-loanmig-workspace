from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import admin_headers, db_connect, new_client, new_token


def _post_parallel(token: str, path: str, payloads: list[dict], workers: int = 20):
    def call(payload: dict):
        client = new_client(token)
        try:
            response = client.post(path, json=payload)
            return response.status_code, response.json()
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(call, payloads))


def test_same_book_concurrent_borrow_never_exceeds_stock():
    token = new_token()
    client = new_client(token)
    try:
        mode = client.post(
            "/api/admin/switch",
            headers={"Authorization": f"Bearer {token}"},
            json={"mode": "new"},
        )
        assert mode.status_code == 200
        for which in ("new", "legacy"):
            with db_connect(which) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE books SET available_copies=1 WHERE id=5990"
                    )
                conn.commit()
        readers = list(range(1900, 1920))
        results = _post_parallel(
            token,
            "/api/loans",
            [{"book_id": 5990, "reader_id": reader_id} for reader_id in readers],
        )
        assert [status for status, _body in results] == [201] * 20, results
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM loans WHERE book_id=5990 AND status='active'"
                )
                active = cur.fetchone()[0]
                cur.execute(
                    "SELECT available_copies FROM books WHERE id=5990"
                )
                available = cur.fetchone()[0]
        assert active == 1, active
        assert available == 0, available
    finally:
        client.close()


def test_duplicate_reader_book_borrow_is_rejected():
    token = new_token()
    client = new_client(token)
    headers = {"Authorization": f"Bearer {token}"}
    try:
        first = client.post("/api/loans", headers=headers, json={"book_id": 5995, "reader_id": 1995})
        assert first.status_code == 201, first.text
        second = client.post("/api/loans", headers=headers, json={"book_id": 5995, "reader_id": 1995})
        assert second.status_code == 409, second.text
        assert second.json()["error"]["code"] == "duplicate_loan"
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM loans WHERE book_id=5995 AND reader_id=1995 "
                    "AND status IN ('active','reserved')"
                )
                assert cur.fetchone()[0] == 1
    finally:
        client.close()


def test_concurrent_renew_increments_only_once():
    token = new_token()
    client = new_client(token)
    headers = {"Authorization": f"Bearer {token}"}
    try:
        created = client.post(
            "/api/loans", headers=headers, json={"book_id": 5994, "reader_id": 1994}
        )
        assert created.status_code == 201, created.text
        loan_id = created.json()["id"]
        for which in ("new", "legacy"):
            with db_connect(which) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE loans SET renewed_count=1 WHERE id=%s", (loan_id,)
                    )
                conn.commit()
        results = _post_parallel(
            token,
            f"/api/loans/{loan_id}/renew",
            [{} for _ in range(6)],
            workers=6,
        )
        statuses = [status for status, _body in results]
        assert statuses.count(200) == 1, results
        assert statuses.count(409) == 5, results
        assert all(
            body["error"]["code"] == "renew_limit_exceeded"
            for status, body in results
            if status == 409
        )
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT renewed_count FROM loans WHERE id=%s", (loan_id,))
                assert cur.fetchone()[0] == 2
        with db_connect("legacy") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT renewed_count FROM loans WHERE id=%s", (loan_id,))
                assert cur.fetchone()[0] == 2
    finally:
        client.close()


def test_import_batch_repeat_does_not_double_insert():
    token = new_token()
    client = new_client(token)
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "batch_id": "pytest-idem-001",
        "readers": [
            {
                "card_no": f"T-IDEM-{index:04d}",
                "name": f"幂等读者{index}",
                "reader_type": "student",
                "pin": "reader123",
            }
            for index in range(1, 4)
        ],
    }
    try:
        first = client.post("/api/admin/readers/import", headers=headers, json=payload)
        assert first.status_code == 201, first.text
        assert first.json()["inserted"] == 3
        assert first.json()["already_applied"] is False
        second = client.post("/api/admin/readers/import", headers=headers, json=payload)
        assert second.status_code == 200, second.text
        assert second.json()["inserted"] == 0
        assert second.json()["already_applied"] is True
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM readers WHERE card_no LIKE 'T-IDEM-%%'"
                )
                assert cur.fetchone()[0] == 3
    finally:
        client.close()


def test_import_10000_rows_under_60_seconds_and_atomic_rollback():
    token = new_token()
    client = new_client(token)
    headers = {"Authorization": f"Bearer {token}"}
    rows = [
        {
            "card_no": f"T10K-{index:05d}",
            "name": f"批量读者{index}",
            "reader_type": ("student", "faculty", "staff", "public")[index % 4],
            "pin": "reader123",
        }
        for index in range(1, 10001)
    ]
    try:
        started = time.perf_counter()
        response = client.post(
            "/api/admin/readers/import",
            headers=headers,
            json={"batch_id": "pytest-10k-v1", "readers": rows},
        )
        elapsed = time.perf_counter() - started
        assert response.status_code == 201, response.text[:1000]
        assert response.json()["inserted"] == 10000
        print(f"IMPORT_10000_SECONDS={elapsed:.3f}")
        assert elapsed < 60, elapsed
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM readers WHERE card_no LIKE 'T10K-%%'")
                assert cur.fetchone()[0] == 10000
        bad = {
            "batch_id": "pytest-rollback-v1",
            "readers": [
                {
                    "card_no": "TROLLBACK-0001",
                    "name": "回滚读者一",
                    "reader_type": "student",
                    "pin": "reader123",
                },
                {
                    "card_no": "TROLLBACK-0002",
                    "name": "回滚读者二",
                    "reader_type": "student",
                    "pin": "reader123",
                },
                {
                    "card_no": "T10K-00001",
                    "name": "重复读者",
                    "reader_type": "student",
                    "pin": "reader123",
                },
            ],
        }
        failed = client.post("/api/admin/readers/import", headers=headers, json=bad)
        assert failed.status_code == 422, failed.text
        with db_connect("new") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM readers WHERE card_no LIKE 'TROLLBACK-%%'"
                )
                assert cur.fetchone()[0] == 0
                cur.execute(
                    "SELECT count(*) FROM import_batches WHERE batch_id='pytest-rollback-v1'"
                )
                assert cur.fetchone()[0] == 0
    finally:
        client.close()
