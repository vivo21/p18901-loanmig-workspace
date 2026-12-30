from __future__ import annotations

import os
import random
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "new_fastapi" / "backend"))

from app.auth import hash_pin
from app.config import today
from app.database import Base, SessionLocal, engine
from app.models import Book, Loan, Reader, RuntimeSwitch
from app import rules

SEED = 20261229
READER_COUNT = 2000
BOOK_COUNT = 6000
LOAN_COUNT = 50000
RETURNED_COUNT = 45000
ACTIVE_COUNT = 4000

READER_TYPE_CYCLE = ["student"] * 5 + ["faculty"] * 2 + ["staff"] * 2 + ["public"]
TITLES = [
    "山海之间", "星河纪事", "城市与记忆", "微光里的花园", "向海而行",
    "时间的褶皱", "北方来信", "万物简史", "安静的河", "编程的艺术",
    "数据之美", "春山可望", "长夜将明", "纸上博物馆", "风从东方来",
    "教育的方法", "经济学的日常", "艺术的边界", "童年的秘密", "参考的尺度",
]
AUTHORS = [
    "林知远", "陈清和", "周望舒", "沈星河", "许微澜",
    "陆青禾", "顾南乔", "苏砚秋", "叶明川", "白若云",
]


def _reader_type(index: int) -> str:
    return READER_TYPE_CYCLE[(index - 1) % len(READER_TYPE_CYCLE)]


def seed(reset: bool = True) -> dict[str, int]:
    if reset:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    with SessionLocal() as switch_session:
        switch_session.add(
            RuntimeSwitch(id=1, mode=os.environ.get("LOANMIG_INITIAL_MODE", "new"))
        )
        switch_session.commit()
    rng = random.Random(SEED)
    current = today()
    db = SessionLocal()
    try:
        for index in range(1, BOOK_COUNT + 1):
            category = list(rules.CATEGORIES)[(index - 1) % len(rules.CATEGORIES)]
            title = f"{TITLES[(index - 1) % len(TITLES)]}·{index:04d}"
            total = 4 if index <= 3000 else 3
            db.add(
                Book(
                    id=index,
                    isbn=f"978700{index:07d}",
                    title=title,
                    author=AUTHORS[(index - 1) % len(AUTHORS)],
                    category=category,
                    publisher="云栖出版社",
                    published_year=2000 + (index % 26),
                    description=f"《{title}》为全合成馆藏样本，用于借阅迁移契约与黄金语料比对。",
                    total_copies=total,
                    available_copies=total,
                )
            )
        for index in range(1, READER_COUNT + 1):
            reader_type = _reader_type(index)
            role = "admin" if index == 1 else "reader"
            name = "馆务管理员" if index == 1 else f"读者{index:04d}"
            db.add(
                Reader(
                    id=index,
                    card_no=f"C{index:04d}",
                    name=name,
                    reader_type=reader_type,
                    role=role,
                    pin_hash=hash_pin("admin123" if index == 1 else "reader123"),
                )
            )
        db.flush()

        for index in range(1, LOAN_COUNT + 1):
            book_id = ((index - 1) % BOOK_COUNT) + 1
            reader_id = ((index - 1) % READER_COUNT) + 1
            category = list(rules.CATEGORIES)[(book_id - 1) % len(rules.CATEGORIES)]
            if index <= RETURNED_COUNT:
                borrowed = current - timedelta(days=30 + (index % 600))
                due = borrowed + timedelta(
                    days=rules.policy_for(_reader_type(reader_id), category)["loan_days"]
                )
                returned = due + timedelta(days=index % 9 - 3)
                db.add(
                    Loan(
                        id=index,
                        book_id=book_id,
                        reader_id=reader_id,
                        status="returned",
                        borrowed_at=borrowed,
                        due_at=due,
                        returned_at=max(borrowed + timedelta(days=1), returned),
                        reserved_at=None,
                        renewed_count=index % 3,
                        fine_cents=0,
                    )
                )
            elif index <= ACTIVE_COUNT + RETURNED_COUNT:
                active_index = index - RETURNED_COUNT
                active_book = ((active_index - 1) % 3000) + 1
                active_reader = ((active_index - 1) % READER_COUNT) + 1
                borrowed = current - timedelta(days=2 + (active_index % 31))
                due = borrowed + timedelta(
                    days=rules.policy_for(
                        _reader_type(active_reader),
                        list(rules.CATEGORIES)[(active_book - 1) % len(rules.CATEGORIES)],
                    )["loan_days"]
                )
                db.add(
                    Loan(
                        id=index,
                        book_id=active_book,
                        reader_id=active_reader,
                        status="active",
                        borrowed_at=borrowed,
                        due_at=due,
                        returned_at=None,
                        reserved_at=None,
                        renewed_count=active_index % 2,
                        fine_cents=0,
                    )
                )
            else:
                reserved_index = index - RETURNED_COUNT - ACTIVE_COUNT
                db.add(
                    Loan(
                        id=index,
                        book_id=reserved_index,
                        reader_id=((reserved_index + 500) % READER_COUNT) + 1,
                        status="reserved",
                        borrowed_at=None,
                        due_at=None,
                        returned_at=None,
                        reserved_at=current - timedelta(days=reserved_index % 12),
                        renewed_count=0,
                        fine_cents=0,
                    )
                )
            if index % 5000 == 0:
                db.flush()
        db.flush()

        for book in db.query(Book).all():
            active = (
                db.query(Loan)
                .filter(Loan.book_id == book.id, Loan.status == "active")
                .count()
            )
            book.available_copies = max(0, book.total_copies - active)
        for table in ("books", "readers", "loans"):
            db.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"(SELECT COALESCE(MAX(id), 0) FROM {table}))"
                )
            )
        db.commit()
        return {
            "books": db.query(Book).count(),
            "readers": db.query(Reader).count(),
            "loans": db.query(Loan).count(),
            "returned": db.query(Loan).filter(Loan.status == "returned").count(),
            "active": db.query(Loan).filter(Loan.status == "active").count(),
            "reserved": db.query(Loan).filter(Loan.status == "reserved").count(),
            "seed": SEED,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    result = seed(reset=os.environ.get("LOANMIG_SEED_RESET", "1") == "1")
    print("seeded", result)
