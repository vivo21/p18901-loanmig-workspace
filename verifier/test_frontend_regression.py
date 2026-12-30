from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    FRONTEND,
    legacy_client,
    node_env,
    npm_command,
)


def _run_frontend(script: str, timeout: int = 180):
    return subprocess.run(
        [npm_command(), "run", script],
        cwd=str(FRONTEND),
        env=node_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
    )


def test_frontend_build_succeeds():
    result = _run_frontend("build")
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    index = FRONTEND / "dist" / "index.html"
    assert index.exists() and index.stat().st_size > 0
    javascript = list((FRONTEND / "dist" / "assets").glob("*.js"))
    assert javascript and all(path.stat().st_size > 0 for path in javascript)


def test_frontend_vitest_first_screen_renders():
    with tempfile.TemporaryDirectory() as temp_dir:
        report = Path(temp_dir) / "vitest-report.json"
        result = subprocess.run(
            [
                npm_command(),
                "test",
                "--",
                "--reporter=json",
                f"--outputFile={report}",
            ],
            cwd=str(FRONTEND),
            env=node_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
        )
        assert result.returncode == 0, result.stdout + "\n" + result.stderr
        assert report.exists(), result.stdout + "\n" + result.stderr
        data = json.loads(report.read_text(encoding="utf-8"))
        assert data.get("success") is True
        passed_titles = [
            assertion.get("fullName") or assertion.get("title", "")
            for suite in data.get("testResults", [])
            for assertion in suite.get("assertionResults", [])
            if assertion.get("status") == "passed"
        ]
        assert passed_titles, data
        for keyword in ("标题", "书目", "借阅记录", "登录表单"):
            assert any(keyword in title for title in passed_titles), (
                keyword,
                passed_titles,
            )


def test_legacy_eight_contract_endpoints_are_accessible():
    old = legacy_client()
    try:
        requests = [
            ("get", "/api/books?page=1&page_size=1", None, 200),
            ("get", "/api/books/1", None, 200),
            ("get", "/api/readers/1", None, 200),
            ("get", "/api/loans/1", None, 200),
            ("get", "/api/loans?page=1&page_size=2", None, 200),
        ]
        for method, path, body, status in requests:
            response = old.request(method, path, json=body) if body is not None else old.request(method, path)
            assert response.status_code == status, (path, response.text)
        created = old.post(
            "/api/loans", json={"book_id": 5989, "reader_id": 1992}
        )
        assert created.status_code == 201, created.text
        loan_id = created.json()["id"]
        renewed = old.post(f"/api/loans/{loan_id}/renew")
        assert renewed.status_code == 200, renewed.text
        returned = old.post(f"/api/loans/{loan_id}/return")
        assert returned.status_code == 200, returned.text
        assert returned.json()["loan"]["status"] == "returned"
    finally:
        old.close()
