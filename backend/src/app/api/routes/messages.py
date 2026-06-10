from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import Select, func, select

from app.api.deps import Db, Operator, Viewer, client_ip, get_clock
from app.api.schemas import MessageOut, Page, PhoneHistoryOut
from app.domain.errors import Invalid
from app.domain.phones import normalize_kz
from app.domain.reconcile import requeue_message
from app.domain.rendering import ALMATY
from app.domain.states import MessageStatus
from app.infra.audit import record_audit
from app.infra.clock import Clock
from app.infra.excel.exporter import write_xlsx
from app.infra.models import Campaign, Message, Stage, StopListEntry

router = APIRouter(tags=["messages"])

EXPORT_LIMIT = 100_000


def _message_out(message: Message, campaign_name: str, stage_no: int) -> MessageOut:
    return MessageOut(
        id=message.id,
        campaign_id=message.campaign_id,
        campaign_name=campaign_name,
        stage_no=stage_no,
        phone=message.phone,
        object_name=message.object_name,
        text=message.text,
        status=MessageStatus(message.status),
        attempts=message.attempts,
        sent_at=message.sent_at,
        final_status_at=message.final_status_at,
        provider_message_id=message.provider_message_id,
        provider_status=message.provider_status,
        segments=message.segments,
        last_error=message.last_error,
        is_dry_run=message.is_dry_run,
        created_at=message.created_at,
    )


def _journal_query(
    campaign_id: int | None,
    stage_no: int | None,
    status: MessageStatus | None,
    phone: str | None,
    object_name: str | None,
    date_from: datetime | None,
    date_to: datetime | None,
) -> Select[tuple[Message, str, int]]:
    stmt = (
        select(Message, Campaign.name, Stage.stage_no)
        .join(Campaign, Campaign.id == Message.campaign_id)
        .join(Stage, Stage.id == Message.stage_id)
    )
    if campaign_id is not None:
        stmt = stmt.where(Message.campaign_id == campaign_id)
    if stage_no is not None:
        stmt = stmt.where(Stage.stage_no == stage_no)
    if status is not None:
        stmt = stmt.where(Message.status == status.value)
    if phone:
        normalized = normalize_kz(phone)
        stmt = stmt.where(Message.phone == (normalized or phone))
    if object_name:
        stmt = stmt.where(Message.object_name.ilike(f"%{object_name}%"))
    if date_from is not None:
        stmt = stmt.where(Message.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Message.created_at <= date_to)
    return stmt.order_by(Message.id.desc())


@router.get("/messages")
async def journal(
    db: Db,
    _user: Viewer,
    campaign_id: int | None = None,
    stage_no: int | None = None,
    status: MessageStatus | None = None,
    phone: str | None = None,
    object_name: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
) -> Page[MessageOut]:
    stmt = _journal_query(campaign_id, stage_no, status, phone, object_name, date_from, date_to)
    total = (
        await db.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))
    ).scalar_one()
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()
    return Page(
        items=[_message_out(m, name, no) for m, name, no in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/messages/export.xlsx")
async def journal_export(
    db: Db,
    _user: Viewer,
    campaign_id: int | None = None,
    stage_no: int | None = None,
    status: MessageStatus | None = None,
    phone: str | None = None,
    object_name: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> Response:
    stmt = _journal_query(campaign_id, stage_no, status, phone, object_name, date_from, date_to)
    rows = (await db.execute(stmt.limit(EXPORT_LIMIT))).all()

    def excel_rows() -> list[list[object]]:
        out: list[list[object]] = []
        for message, campaign_name, no in rows:
            local = message.created_at.astimezone(ALMATY).strftime("%d.%m.%Y %H:%M")
            out.append(
                [
                    message.phone,
                    message.object_name,
                    campaign_name,
                    no,
                    local,
                    message.text or "",
                    message.status,
                    message.segments or "",
                    message.last_error or "",
                ]
            )
        return out

    content = write_xlsx(
        ["Телефон", "Объект", "Кампания", "Этап", "Дата/время (Алматы)", "Текст", "Статус",
         "Сегменты", "Ошибка"],
        excel_rows(),
    )
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="journal.xlsx"'},
    )


@router.post("/messages/{message_id}/requeue")
async def requeue(
    message_id: int,
    request: Request,
    db: Db,
    user: Operator,
    clock: Annotated[Clock, Depends(get_clock)],
) -> MessageOut:
    message = await requeue_message(db, message_id, clock)
    record_audit(
        db, user_id=user.id, action="message.requeue", entity_type="message",
        entity_id=str(message_id), ip=client_ip(request),
    )
    await db.commit()
    campaign_name, stage_no = (
        await db.execute(
            select(Campaign.name, Stage.stage_no)
            .join(Stage, Stage.campaign_id == Campaign.id)
            .where(Stage.id == message.stage_id)
        )
    ).one()
    return _message_out(message, campaign_name, stage_no)


@router.get("/phones/{phone}/history")
async def phone_history(phone: str, db: Db, _user: Viewer) -> PhoneHistoryOut:
    normalized = normalize_kz(phone)
    if normalized is None:
        raise Invalid("Некорректный номер телефона")
    stmt = _journal_query(None, None, None, normalized, None, None, None)
    rows = (await db.execute(stmt.limit(500))).all()
    in_stop = (
        await db.execute(select(StopListEntry.phone).where(StopListEntry.phone == normalized))
    ).scalar_one_or_none()
    return PhoneHistoryOut(
        phone=normalized,
        in_stop_list=in_stop is not None,
        total_messages=len(rows),
        messages=[_message_out(m, name, no) for m, name, no in rows],
    )
