from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "new_fastapi" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import app.domain.fines as fines
import app.domain.policies as policies
import app.domain.reservations as reservations

GOLDEN = ROOT / "golden" / "loan_golden_600.jsonl"


def evaluate(rule_input: dict) -> dict:
    return policies.evaluation_for(**rule_input)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8231")
    parser.add_argument("--golden", default=str(GOLDEN))
    parser.add_argument("--skip-api", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("LOANMIG_TOKEN", "")
    cases = [
        json.loads(line)
        for line in Path(args.golden).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rule_diffs: list[str] = []
    api_diffs: list[str] = []
    for case in cases:
        actual = evaluate(case["rule_input"])
        if actual != case["rule_expected"]:
            rule_diffs.append(f"case={case['case_id']} expected={case['rule_expected']} actual={actual}")
    if not args.skip_api:
        if not token:
            print("LOANMIG_TOKEN is required unless --skip-api is set", file=sys.stderr)
            return 2
        client = httpx.Client(
            base_url=args.base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
        for case in cases:
            response = client.get(f"/api/loans/{case['loan_id']}")
            if response.status_code != 200:
                api_diffs.append(
                    f"case={case['case_id']} loan={case['loan_id']} status={response.status_code}"
                )
            elif response.json() != case["api_expected"]:
                api_diffs.append(
                    f"case={case['case_id']} loan={case['loan_id']} body differs"
                )
    print(
        f"cases={len(cases)} rule_differences={len(rule_diffs)} "
        f"api_differences={len(api_diffs)}"
    )
    for item in (rule_diffs + api_diffs)[:20]:
        print("DIFF", item)
    return 1 if rule_diffs or api_diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
