from datetime import datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import Admin, Db
from app.api.schemas import AuditOut, Page
from app.infra.models import AuditLog, User

router = APIRouter(prefix="/audit-log", tags=["audit"])


@router.get("")
async def list_audit(
    db: Db,
    _admin: Admin,
    user_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
) -> Page[AuditOut]:
    stmt = select(AuditLog, User.login).outerjoin(User, User.id == AuditLog.user_id)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    total = (
        await db.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return Page(
        items=[
            AuditOut(
                id=entry.id,
                user_id=entry.user_id,
                user_login=login,
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                payload=entry.payload,
                ip=entry.ip,
                created_at=entry.created_at,
            )
            for entry, login in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
