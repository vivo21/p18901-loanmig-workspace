from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from sqlalchemy import func, select, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "new_fastapi" / "backend"))

from app.database import LegacySessionLocal, SessionLocal
from app.models import Book, Loan, MigrationRun, Reader

TABLES = [
    ("books", Book, ["id", "isbn", "title", "author", "category", "publisher", "published_year", "description", "total_copies", "available_copies"]),
    ("readers", Reader, ["id", "card_no", "name", "reader_type", "role", "pin_hash"]),
    ("loans", Loan, ["id", "book_id", "reader_id", "status", "borrowed_at", "due_at", "returned_at", "reserved_at", "renewed_count", "fine_cents"]),
]


def _serialize(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def migrate(run_key: str, truncate: bool = False) -> dict:
    source = LegacySessionLocal()
    target = SessionLocal()
    try:
        existing = target.execute(
            select(MigrationRun).where(MigrationRun.run_key == run_key)
        ).scalar_one_or_none()
        if existing is not None:
            return {"run_key": run_key, "already_applied": True, "checksum": existing.checksum}
        if truncate:
            for table, _model, _columns in reversed(TABLES):
                target.execute(text(f"TRUNCATE TABLE {table} RESTART IDENTITY"))
        checksum_hash = hashlib.sha256()
        counts: dict[str, int] = {}
        for table, model, columns in TABLES:
            rows = source.execute(select(model).order_by(model.id)).scalars().all()
            counts[table] = len(rows)
            payload = [
                {column: _serialize(getattr(row, column)) for column in columns}
                for row in rows
            ]
            for item in payload:
                checksum_hash.update(
                    json.dumps(item, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
                )
            existing_ids = set(target.execute(select(model.id)).scalars())
            new_rows = [item for item in payload if item["id"] not in existing_ids]
            if new_rows:
                target.execute(model.__table__.insert(), new_rows)
            for name in (table,):
                target.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{name}', 'id'), "
                        f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {name}), 1))"
                    )
                )
        checksum = checksum_hash.hexdigest()
        target.add(
            MigrationRun(
                run_key=run_key,
                source_rows=sum(counts.values()),
                target_rows=sum(counts.values()),
                checksum=checksum,
            )
        )
        target.commit()
        return {"run_key": run_key, "already_applied": False, "checksum": checksum, "counts": counts}
    finally:
        source.close()
        target.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-key", default="loanmig-20261229-v1")
    parser.add_argument("--truncate", action="store_true")
    args = parser.parse_args()
    print(json.dumps(migrate(args.run_key, args.truncate), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
