from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "loanmig" / "support"))

from verifier_support import (
    NEW_URL,
    REPO,
    admin_headers,
    ensure_new_mode,
    golden_cases,
    new_client,
    new_token,
)

def test_600_golden_rule_cases_match_legacy_oracle():
    from app.domain import policies

    cases = golden_cases()
    assert len(cases) == 600
    differences = []
    for case in cases:
        actual = policies.evaluation_for(**case["rule_input"])
        if actual != case["rule_expected"]:
            differences.append((case["case_id"], case["rule_expected"], actual))
    assert not differences, differences[:3]


def test_600_golden_api_snapshots_match_new_service():
    ensure_new_mode()
    cases = golden_cases()
    assert len(cases) == 600
    client = new_client(new_token())
    try:
        differences = []
        for case in cases:
            response = client.get(f"/api/loans/{case['loan_id']}")
            if response.status_code != 200:
                differences.append((case["case_id"], response.status_code))
            elif response.json() != case["api_expected"]:
                differences.append((case["case_id"], "body"))
        assert not differences, differences[:10]
    finally:
        client.close()


def test_comparator_cli_reports_zero_differences():
    ensure_new_mode()
    env = dict(os.environ)
    env["LOANMIG_TOKEN"] = new_token()
    command = [
        sys.executable,
        str(REPO / "loanmig" / "comparator" / "compare_golden.py"),
        "--base-url",
        NEW_URL,
    ]
    result = subprocess.run(
        command,
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert "cases=600 rule_differences=0 api_differences=0" in result.stdout
    print(result.stdout.strip())
