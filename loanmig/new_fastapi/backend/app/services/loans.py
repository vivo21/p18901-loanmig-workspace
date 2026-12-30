from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import rules
from ..config import today
from ..errors import ApiError
from ..models import Book, Loan, Reader
from ..pagination import page_payload
from ..serializers import loan_dict

LOAN_STATUSES = {"active", "returned", "reserved"}


def _permission(actor: dict, loan: Loan) -> None:
    if actor["role"] != "admin" and actor["reader_id"] != loan.reader_id:
        raise ApiError(403, "forbidden", "当前身份无权处理该借阅")


class LoanService:
    """Initial target scaffold: rules and queries still live in this service."""

    def __init__(self, db: Session):
        self.db = db

    def _payloads(self, loans: list[Loan]) -> list[dict]:
        result = []
        for loan in loans:
            book = self.db.get(Book, loan.book_id)
            reader = self.db.get(Reader, loan.reader_id)
            if book is None or reader is None:
                raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
            queue_position = None
            if loan.status == "reserved" and loan.reserved_at is not None:
                queue_position = self.db.execute(
                    select(func.count())
                    .select_from(Loan)
                    .where(
                        Loan.book_id == loan.book_id,
                        Loan.status == "reserved",
                        Loan.reserved_at <= loan.reserved_at,
                        Loan.id <= loan.id,
                    )
                ).scalar_one()
            result.append(loan_dict(loan, book, reader, queue_position))
        return result

    def get_loan(self, actor: dict, loan_id: int) -> dict:
        loan = self.db.get(Loan, loan_id)
        if loan is None:
            raise ApiError(404, "not_found", "借阅记录不存在")
        _permission(actor, loan)
        return self._payloads([loan])[0]

    def list_loans(
        self,
        actor: dict,
        *,
        status: str,
        requested_reader: int | None,
        page: int,
        page_size: int,
    ) -> dict:
        if status and status not in LOAN_STATUSES:
            raise ApiError(422, "validation_error", "未知的借阅状态")
        if actor["role"] != "admin":
            if requested_reader is not None and requested_reader != actor["reader_id"]:
                raise ApiError(403, "forbidden", "当前身份无权查看该读者")
            requested_reader = actor["reader_id"]
        query = select(Loan)
        if requested_reader is not None:
            query = query.where(Loan.reader_id == requested_reader)
        if status:
            query = query.where(Loan.status == status)
        total = self.db.execute(
            select(func.count()).select_from(query.subquery())
        ).scalar_one()
        rows = (
            self.db.execute(
                query.order_by(Loan.id.asc()).offset((page - 1) * page_size).limit(page_size)
            )
            .scalars()
            .all()
        )
        return page_payload(self._payloads(list(rows)), int(total), page, page_size)

    def borrow(self, actor: dict, book_id: int, reader_id: int | None) -> dict:
        if reader_id is None:
            reader_id = actor["reader_id"]
        if actor["role"] != "admin" and reader_id != actor["reader_id"]:
            raise ApiError(403, "forbidden", "当前身份无权为该读者借阅")
        book = self.db.get(Book, book_id)
        if book is None:
            raise ApiError(404, "not_found", "图书不存在")
        reader = self.db.get(Reader, reader_id)
        if reader is None:
            raise ApiError(404, "not_found", "读者不存在")
        policy = rules.policy_for(reader.reader_type, book.category)
        current = self.db.execute(
            select(func.count())
            .select_from(Loan)
            .where(
                Loan.reader_id == reader_id,
                Loan.status.in_(["active", "reserved"]),
            )
        ).scalar_one()
        if current >= policy["max_loans"]:
            raise ApiError(409, "loan_limit_reached", "读者借阅或预约数量已达上限")
        duplicate = self.db.execute(
            select(Loan).where(
                Loan.reader_id == reader_id,
                Loan.book_id == book_id,
                Loan.status.in_(["active", "reserved"]),
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise ApiError(409, "duplicate_loan", "同一读者不能重复持有或预约同一本书")
        if book.available_copies > 0:
            loan = Loan(
                book_id=book_id,
                reader_id=reader_id,
                status="active",
                borrowed_at=today(),
                due_at=today() + timedelta(days=policy["loan_days"]),
                returned_at=None,
                reserved_at=None,
                renewed_count=0,
                fine_cents=0,
            )
            book.available_copies -= 1
        else:
            loan = Loan(
                book_id=book_id,
                reader_id=reader_id,
                status="reserved",
                borrowed_at=None,
                due_at=None,
                returned_at=None,
                reserved_at=today(),
                renewed_count=0,
                fine_cents=0,
            )
        self.db.add(loan)
        self.db.flush()
        return self._payloads([loan])[0]

    def renew(self, actor: dict, loan_id: int) -> dict:
        loan = self.db.get(Loan, loan_id)
        if loan is None:
            raise ApiError(404, "not_found", "借阅记录不存在")
        _permission(actor, loan)
        if loan.status != "active":
            raise ApiError(409, "invalid_transition", "只有借阅中的记录可以续借")
        book = self.db.get(Book, loan.book_id)
        reader = self.db.get(Reader, loan.reader_id)
        if book is None or reader is None:
            raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
        evaluation = rules.evaluation_for(
            reader_type=reader.reader_type,
            category=book.category,
            borrowed_at=loan.borrowed_at,
            due_at=loan.due_at,
            returned_at=None,
            renewed_count=loan.renewed_count,
            status=loan.status,
            today=today(),
        )
        if evaluation["overdue_days"] > 0:
            raise ApiError(409, "overdue_renew_forbidden", "逾期借阅不能续借")
        if loan.renewed_count >= evaluation["renew_limit"]:
            raise ApiError(409, "renew_limit_exceeded", "续借次数已达上限")
        loan.renewed_count += 1
        loan.due_at = loan.due_at + timedelta(days=evaluation["loan_days"])
        self.db.flush()
        return self._payloads([loan])[0]

    def return_loan(self, actor: dict, loan_id: int) -> dict:
        loan = self.db.get(Loan, loan_id)
        if loan is None:
            raise ApiError(404, "not_found", "借阅记录不存在")
        _permission(actor, loan)
        if loan.status != "active":
            raise ApiError(409, "invalid_transition", "只有借阅中的记录可以归还")
        book = self.db.get(Book, loan.book_id)
        reader = self.db.get(Reader, loan.reader_id)
        if book is None or reader is None:
            raise ApiError(409, "invalid_transition", "借阅关联数据不完整")
        evaluation = rules.evaluation_for(
            reader_type=reader.reader_type,
            category=book.category,
            borrowed_at=loan.borrowed_at,
            due_at=loan.due_at,
            returned_at=today(),
            renewed_count=loan.renewed_count,
            status="returned",
            today=today(),
        )
        loan.status = "returned"
        loan.returned_at = today()
        loan.fine_cents = evaluation["fine_cents"]
        reservation = self.db.execute(
            select(Loan)
            .where(Loan.book_id == book.id, Loan.status == "reserved")
            .order_by(Loan.reserved_at.asc(), Loan.id.asc())
            .limit(1)
        ).scalar_one_or_none()
        promoted_id = None
        if reservation is not None:
            res_reader = self.db.get(Reader, reservation.reader_id)
            if res_reader is None:
                raise ApiError(409, "invalid_transition", "预约读者数据不完整")
            res_policy = rules.policy_for(res_reader.reader_type, book.category)
            reservation.status = "active"
            reservation.borrowed_at = today()
            reservation.due_at = today() + timedelta(days=res_policy["loan_days"])
            reservation.returned_at = None
            reservation.renewed_count = 0
            reservation.fine_cents = 0
            promoted_id = reservation.id
        else:
            book.available_copies = min(book.total_copies, book.available_copies + 1)
        self.db.flush()
        return {"loan": self._payloads([loan])[0], "promoted_loan_id": promoted_id}
