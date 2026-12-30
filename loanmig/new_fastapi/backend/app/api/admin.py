from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select

from ..auth import actor_from_request, require_admin
from ..database import SessionLocal
from ..errors import ApiError
from ..models import DualRunDiff, RuntimeSwitch
from ..schemas import ReaderImportRequest, SwitchRequest
from ..services.imports import ReaderImportService

router = APIRouter()


def _get_switch(db) -> RuntimeSwitch:
    row = db.get(RuntimeSwitch, 1)
    if row is None:
        row = RuntimeSwitch(id=1, mode="new", updated_at=datetime.now(timezone.utc), updated_by=None)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/api/admin/switch")
def get_switch(request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        require_admin(actor)
        row = _get_switch(db)
        return {
            "mode": row.mode,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "updated_by": row.updated_by,
        }


@router.post("/api/admin/switch")
def set_switch(payload: SwitchRequest, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        require_admin(actor)
        row = _get_switch(db)
        row.mode = payload.mode
        row.updated_at = datetime.now(timezone.utc)
        row.updated_by = actor["reader_id"]
        db.commit()
        return {
            "mode": row.mode,
            "updated_at": row.updated_at.isoformat(),
            "updated_by": row.updated_by,
        }


@router.get("/api/admin/dualrun/diffs")
def list_diffs(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        require_admin(actor)
        total = db.execute(select(func.count()).select_from(DualRunDiff)).scalar_one()
        rows = (
            db.execute(select(DualRunDiff).order_by(DualRunDiff.id.desc()).limit(limit))
            .scalars()
            .all()
        )
        return {
            "items": [
                {
                    "id": row.id,
                    "request_id": row.request_id,
                    "method": row.method,
                    "path": row.path,
                    "legacy_status": row.legacy_status,
                    "new_status": row.new_status,
                    "differences": row.differences,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
                for row in rows
            ],
            "total": int(total),
        }


@router.delete("/api/admin/dualrun/diffs")
def clear_diffs(request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        require_admin(actor)
        result = db.execute(delete(DualRunDiff))
        db.commit()
        return {"deleted": result.rowcount or 0}


@router.post("/api/admin/readers/import")
def import_readers(payload: ReaderImportRequest, request: Request):
    with SessionLocal() as db:
        actor = actor_from_request(request, db)
        require_admin(actor)
        body, status_code = ReaderImportService(db).import_batch(
            payload.batch_id, payload.readers
        )
        return JSONResponse(status_code=status_code, content=body)
