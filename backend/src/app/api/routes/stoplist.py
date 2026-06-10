from fastapi import APIRouter, Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.deps import Db, Operator, Viewer, client_ip
from app.api.schemas import OkOut, StopListAdd, StopListAddResult, StopListItem
from app.domain.errors import NotFound
from app.domain.phones import normalize_kz
from app.infra.audit import record_audit
from app.infra.models import StopListEntry

router = APIRouter(prefix="/stop-list", tags=["stop-list"])


@router.get("")
async def list_stop(db: Db, _user: Viewer) -> list[StopListItem]:
    rows = (
        await db.execute(select(StopListEntry).order_by(StopListEntry.added_at.desc()))
    ).scalars().all()
    return [
        StopListItem(phone=r.phone, reason=r.reason, added_at=r.added_at) for r in rows
    ]


@router.post("")
async def add_to_stop(
    body: StopListAdd, request: Request, db: Db, user: Operator
) -> StopListAddResult:
    added = 0
    invalid: list[str] = []
    seen: set[str] = set()
    for raw in body.phones:
        phone = normalize_kz(raw)
        if phone is None:
            if raw.strip():
                invalid.append(raw)
            continue
        if phone in seen:
            continue
        seen.add(phone)
        stmt = pg_insert(StopListEntry).values(phone=phone, reason=body.reason, added_by=user.id)
        result = await db.execute(stmt.on_conflict_do_nothing(index_elements=[StopListEntry.phone]))
        added += getattr(result, "rowcount", 0) or 0
    record_audit(
        db, user_id=user.id, action="stoplist.add", entity_type="stop_list", entity_id="-",
        payload={"added": added, "invalid": len(invalid)}, ip=client_ip(request),
    )
    await db.commit()
    return StopListAddResult(added=added, invalid=invalid)


@router.delete("/{phone}")
async def remove_from_stop(phone: str, request: Request, db: Db, user: Operator) -> OkOut:
    normalized = normalize_kz(phone) or phone
    result = await db.execute(delete(StopListEntry).where(StopListEntry.phone == normalized))
    if not (getattr(result, "rowcount", 0) or 0):
        raise NotFound("Номер не найден в стоп-листе")
    record_audit(
        db, user_id=user.id, action="stoplist.remove", entity_type="stop_list",
        entity_id=normalized, ip=client_ip(request),
    )
    await db.commit()
    return OkOut()
