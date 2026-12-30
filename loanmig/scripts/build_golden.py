from __future__ import annotations

import argparse
import importlib.util
import json
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "golden" / "loan_golden_600.jsonl"
TODAY = date(2026, 12, 29)


def load_legacy_rules():
    spec = importlib.util.spec_from_file_location(
        "legacy_rules", ROOT / "legacy_flask" / "rules.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def build(base_url: str, card_no: str, pin: str) -> list[dict]:
    rules = load_legacy_rules()
    client = httpx.Client(base_url=base_url.rstrip("/"), timeout=60)
    login = client.post("/api/session", json={"card_no": card_no, "pin": pin})
    if login.status_code != 200:
        raise SystemExit(f"legacy login failed: {login.status_code} {login.text}")
    reader_types = ["student", "faculty", "staff", "public"]
    categories = list(rules.CATEGORIES)
    cases: list[dict] = []
    for index in range(1, 601):
        reader_type = reader_types[(index - 1) % 4]
        category = categories[((index - 1) // 4) % 8]
        bucket = index % 10
        status = "active" if bucket < 6 else "returned" if bucket < 9 else "reserved"
        borrowed = TODAY - timedelta(days=5 + (index % 60))
        policy = rules.policy_for(reader_type, category)
        if status == "reserved":
            borrowed_at = None
            due_at = None
            returned_at = None
        else:
            borrowed_at = borrowed.isoformat()
            due_at = (borrowed + timedelta(days=policy["loan_days"])).isoformat()
            returned_at = (
                (date.fromisoformat(due_at) + timedelta(days=(index % 17) - 5)).isoformat()
                if status == "returned"
                else None
            )
        rule_input = {
            "reader_type": reader_type,
            "category": category,
            "borrowed_at": borrowed_at,
            "due_at": due_at,
            "returned_at": returned_at,
            "renewed_count": index % 5,
            "status": status,
            "today": TODAY.isoformat(),
        }
        rule_expected = rules.evaluation_for(**rule_input)
        if index <= 450:
            loan_id = index
        elif index <= 550:
            loan_id = 45000 + (index - 450)
        else:
            loan_id = 49000 + (index - 550)
        response = client.get(f"/api/loans/{loan_id}")
        if response.status_code != 200:
            raise SystemExit(
                f"legacy loan {loan_id} failed: {response.status_code} {response.text}"
            )
        cases.append(
            {
                "case_id": index,
                "loan_id": loan_id,
                "rule_input": rule_input,
                "rule_expected": rule_expected,
                "api_expected": response.json(),
            }
        )
    return cases


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:9003")
    parser.add_argument("--card-no", default="C0001")
    parser.add_argument("--pin", default="admin123")
    parser.add_argument("--output", default=str(GOLDEN))
    args = parser.parse_args()
    cases = build(args.base_url, args.card_no, args.pin)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "\n".join(json.dumps(case, ensure_ascii=False, sort_keys=True) for case in cases) + "\n",
        encoding="utf-8",
    )
    print(f"cases={len(cases)} output={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
