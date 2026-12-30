from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import hash_pin
from ..errors import ApiError
from ..models import ImportBatch, Reader
from ..schemas import ReaderImportRow


class ReaderImportService:
    """Initial scaffold: reader import still commits row by row."""

    def __init__(self, db: Session):
        self.db = db

    def import_batch(
        self, batch_id: str, rows: list[ReaderImportRow]
    ) -> tuple[dict, int]:
        next_id = (
            self.db.execute(select(func.max(Reader.id))).scalar_one() or 0
        ) + 1
        # The migration target replaces this row-by-row path with one transaction.
        for row in rows[:500]:
            exists = self.db.execute(
                select(Reader.id).where(Reader.card_no == row.card_no)
            ).scalar_one_or_none()
            if exists is not None:
                raise ApiError(422, "validation_error", "借书证号已存在")
            reader_id = row.id if row.id is not None else next_id
            next_id = max(next_id, reader_id) + 1
            self.db.add(
                Reader(
                    id=reader_id,
                    card_no=row.card_no,
                    name=row.name,
                    reader_type=row.reader_type,
                    role="reader",
                    pin_hash=hash_pin(row.pin),
                )
            )
            self.db.commit()
        self.db.add(ImportBatch(batch_id=batch_id, inserted=len(rows[:500])))
        self.db.commit()
        return (
            {
                "batch_id": batch_id,
                "inserted": len(rows[:500]),
                "already_applied": False,
            },
            201,
        )
