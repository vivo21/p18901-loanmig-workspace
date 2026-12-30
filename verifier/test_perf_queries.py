from __future__ import annotations

import math
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    admin_headers,
    ensure_new_mode,
    legacy_client,
    new_client,
    new_log_file,
    new_token,
)


def _p95(times: list[float]) -> float:
    ordered = sorted(times)
    index = max(0, min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1))
    return ordered[index]


def _sample(client, path: str, headers: dict | None = None, count: int = 30) -> float:
    for _ in range(5):
        assert client.get(path, headers=headers).status_code == 200
    times = []
    for _ in range(count):
        started = time.perf_counter()
        response = client.get(path, headers=headers)
        times.append(time.perf_counter() - started)
        assert response.status_code == 200
    return _p95(times)


def test_loans_p95_not_over_1_2x_legacy():
    ensure_new_mode()
    admin = admin_headers()
    new = new_client()
    old = legacy_client()
    try:
        path = "/api/loans?page=1&page_size=20&status=active"
        new_rounds = []
        old_rounds = []
        for _ in range(3):
            old_rounds.append(_sample(old, path))
            new_rounds.append(_sample(new, path, headers=admin))
        new_p95 = statistics.median(new_rounds)
        old_p95 = statistics.median(old_rounds)
        print(
            f"LOANS_P95_SECONDS new={new_p95:.6f} old={old_p95:.6f} ratio={new_p95 / old_p95:.3f}"
        )
        assert new_p95 <= old_p95 * 1.2, (new_p95, old_p95)
    finally:
        new.close()
        old.close()


def test_health_200_and_request_id_in_log():
    ensure_new_mode()
    client = new_client()
    try:
        request_id = "pytest-health-0001"
        response = client.get("/health", headers={"X-Request-ID": request_id})
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok" and body["service"] == "loanmig-new"
        assert response.headers.get("x-request-id") == request_id
        assert body["request_id"] == request_id
        log_text = new_log_file().read_text(encoding="utf-8")
        assert f"request_id={request_id}" in log_text
        assert "path=/health status=200" in log_text
        old = legacy_client(None)
        try:
            old_response = old.get("/health")
            assert old_response.status_code == 200
            assert old_response.headers.get("x-request-id")
        finally:
            old.close()
    finally:
        client.close()


def test_50_concurrent_requests_have_no_errors():
    ensure_new_mode()
    token = new_token()

    def call(_index: int):
        client = new_client(token)
        try:
            response = client.get("/api/books?page=1&page_size=5")
            return response.status_code, len(response.json().get("items", []))
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(call, range(50)))
    assert results == [(200, 5)] * 50, results
