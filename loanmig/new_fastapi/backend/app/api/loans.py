from __future__ import annotations

from fastapi import APIRouter, Query, Request

from ..auth import actor_from_request
from ..database import SessionLocal
from ..schemas import LoanCreateRequest
from ..services.loans import LoanService

router = APIRouter()


@router.get("/api/loans/{loan_id}")
def get_loan(loan_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        return LoanService(db).get_loan(actor, loan_id)


@router.get("/api/loans")
def list_loans(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = "",
    reader_id: int | None = Query(None, ge=1),
):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        return LoanService(db).list_loans(
            actor,
            status=status.strip(),
            requested_reader=reader_id,
            page=page,
            page_size=page_size,
        )


@router.post("/api/loans", status_code=201)
def create_loan(payload: LoanCreateRequest, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        result = LoanService(db).borrow(actor, payload.book_id, payload.reader_id)
        db.commit()
        return result


@router.post("/api/loans/{loan_id}/renew")
def renew_loan(loan_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        result = LoanService(db).renew(actor, loan_id)
        db.commit()
        return result


@router.post("/api/loans/{loan_id}/return")
def return_loan(loan_id: int, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        result = LoanService(db).return_loan(actor, loan_id)
        db.commit()
        return result
