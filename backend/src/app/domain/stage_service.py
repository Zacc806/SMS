import hashlib
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import Conflict, Invalid, NotFound
from app.domain.settings_service import get_settings
from app.domain.states import CampaignStatus, MessageStatus, StageStatus
from app.infra.clock import Clock
from app.infra.excel.importer import parse_xlsx
from app.infra.models import (
    Campaign,
    ListUpload,
    Message,
    Recipient,
    Stage,
    StopListEntry,
    UploadRow,
)

UPLOADABLE = frozenset(
    {StageStatus.pending.value, StageStatus.list_uploaded.value, StageStatus.scheduled.value}
)
LAUNCHABLE = frozenset({StageStatus.list_uploaded.value, StageStatus.scheduled.value})
REPORT_ERRORS_CAP = 1000


async def get_stage(db: AsyncSession, campaign_id: int, stage_no: int) -> Stage:
    stage = (
        await db.execute(
            select(Stage).where(Stage.campaign_id == campaign_id, Stage.stage_no == stage_no)
        )
    ).scalar_one_or_none()
    if stage is None:
        raise NotFound("Этап не найден")
    return stage


async def _stop_phones(db: AsyncSession) -> frozenset[str]:
    rows = (await db.execute(select(StopListEntry.phone))).scalars().all()
    return frozenset(rows)


async def _previous_stage_phones(db: AsyncSession, stage: Stage) -> frozenset[str]:
    if stage.stage_no == 1:
        return frozenset()
    previous = (
        await db.execute(
            select(Stage.id).where(
                Stage.campaign_id == stage.campaign_id, Stage.stage_no == stage.stage_no - 1
            )
        )
    ).scalar_one_or_none()
    if previous is None:
        return frozenset()
    phones = (
        await db.execute(select(Recipient.phone).where(Recipient.stage_id == previous))
    ).scalars().all()
    return frozenset(phones)


def upload_report_payload(upload: ListUpload) -> dict[str, Any]:
    return {
        "upload_id": upload.id,
        "filename": upload.filename,
        "total_rows": upload.total_rows,
        "valid": upload.valid_rows,
        "invalid": upload.invalid_rows,
        "duplicates": upload.duplicate_rows,
        "stoplisted": upload.stoplisted_rows,
        "new_vs_previous_stage": upload.report.get("new_vs_previous_stage", 0),
        "applied": upload.applied,
        "errors": upload.report.get("errors", []),
    }


async def upload_list(
    db: AsyncSession,
    campaign_id: int,
    stage_no: int,
    filename: str,
    content: bytes,
    user_id: int | None,
) -> ListUpload:
    stage = await get_stage(db, campaign_id, stage_no)
    if stage.status not in UPLOADABLE:
        raise Conflict("Список нельзя загрузить после запуска этапа")

    result = parse_xlsx(content, await _stop_phones(db))
    if result.total_rows == 0:
        raise Invalid("В файле нет данных (колонка A — телефон, колонка B — объект)")

    previous_phones = await _previous_stage_phones(db, stage)
    new_phones = (
        sum(1 for r in result.rows if r.phone not in previous_phones) if previous_phones else 0
    )
    errors = [
        {
            "row": e.row,
            "raw_phone": e.raw_phone,
            "raw_object": e.raw_object,
            "code": e.code,
            "message": e.message,
        }
        for e in result.errors[:REPORT_ERRORS_CAP]
    ]
    upload = ListUpload(
        stage_id=stage.id,
        filename=filename,
        file_sha256=hashlib.sha256(content).hexdigest(),
        uploaded_by=user_id,
        total_rows=result.total_rows,
        valid_rows=len(result.rows),
        invalid_rows=result.invalid,
        duplicate_rows=result.duplicates,
        stoplisted_rows=result.stoplisted,
        report={"errors": errors, "new_vs_previous_stage": new_phones},
    )
    db.add(upload)
    await db.flush()
    db.add_all(
        UploadRow(upload_id=upload.id, phone=r.phone, object_name=r.object_name) for r in result.rows
    )
    return upload


async def confirm_upload(
    db: AsyncSession, campaign_id: int, stage_no: int, upload_id: int, clock: Clock
) -> Stage:
    stage = await get_stage(db, campaign_id, stage_no)
    if stage.status not in UPLOADABLE:
        raise Conflict("Список нельзя применить после запуска этапа")
    upload = (
        await db.execute(
            select(ListUpload).where(ListUpload.id == upload_id, ListUpload.stage_id == stage.id)
        )
    ).scalar_one_or_none()
    if upload is None:
        raise NotFound("Загрузка не найдена")
    if upload.applied:
        raise Conflict("Эта загрузка уже применена")
    if upload.valid_rows == 0:
        raise Invalid("В загрузке нет ни одного корректного номера")

    await db.execute(delete(Recipient).where(Recipient.stage_id == stage.id))
    rows = (
        await db.execute(select(UploadRow).where(UploadRow.upload_id == upload.id))
    ).scalars().all()
    db.add_all(
        Recipient(stage_id=stage.id, upload_id=upload.id, phone=r.phone, object_name=r.object_name)
        for r in rows
    )
    await db.execute(delete(UploadRow).where(UploadRow.upload_id == upload.id))
    upload.applied = True
    upload.applied_at = clock.now()
    if stage.status == StageStatus.pending.value:
        stage.status = StageStatus.list_uploaded.value
    return stage


async def schedule_stage(
    db: AsyncSession, campaign_id: int, stage_no: int, at: datetime, clock: Clock
) -> Stage:
    stage = await get_stage(db, campaign_id, stage_no)
    if stage.status not in LAUNCHABLE:
        raise Conflict("Этап нельзя запланировать в текущем статусе")
    if at <= clock.now():
        raise Invalid("Время запуска должно быть в будущем")
    stage.status = StageStatus.scheduled.value
    stage.scheduled_at = at
    return stage


async def unschedule_stage(db: AsyncSession, campaign_id: int, stage_no: int) -> Stage:
    stage = await get_stage(db, campaign_id, stage_no)
    if stage.status != StageStatus.scheduled.value:
        raise Conflict("Этап не запланирован")
    stage.status = StageStatus.list_uploaded.value
    stage.scheduled_at = None
    return stage


async def skip_stage(db: AsyncSession, campaign_id: int, stage_no: int, clock: Clock) -> Stage:
    stage = await get_stage(db, campaign_id, stage_no)
    if stage.status not in UPLOADABLE:
        raise Conflict("Этап нельзя пропустить в текущем статусе")
    stage.status = StageStatus.skipped.value
    stage.finished_at = clock.now()
    return stage


async def launch_stage(db: AsyncSession, campaign_id: int, stage_no: int, clock: Clock) -> Stage:
    stage = await get_stage(db, campaign_id, stage_no)
    campaign = (
        await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    ).scalar_one()
    if campaign.status != CampaignStatus.active.value:
        raise Conflict("Кампания не активна")
    if stage.status not in LAUNCHABLE:
        raise Conflict("Этап нельзя запустить в текущем статусе")

    recipients = (
        await db.execute(select(Recipient).where(Recipient.stage_id == stage.id))
    ).scalars().all()
    if not recipients:
        raise Conflict("Нет получателей — загрузите список")

    stop_phones = await _stop_phones(db)
    now = clock.now()
    stage.status = StageStatus.sending.value
    stage.started_at = now
    stage.scheduled_at = None
    for recipient in recipients:
        stopped = recipient.phone in stop_phones
        db.add(
            Message(
                campaign_id=campaign_id,
                stage_id=stage.id,
                phone=recipient.phone,
                object_name=recipient.object_name,
                status=MessageStatus.cancelled.value if stopped else MessageStatus.queued.value,
                next_attempt_at=None if stopped else now,
                final_status_at=now if stopped else None,
                last_error="stop_listed" if stopped else None,
            )
        )
    return stage


async def suggested_launch_times(
    db: AsyncSession, campaign_id: int
) -> dict[int, datetime | None]:
    settings = await get_settings(db)
    stage1_started = (
        await db.execute(
            select(Stage.started_at).where(Stage.campaign_id == campaign_id, Stage.stage_no == 1)
        )
    ).scalar_one_or_none()
    if stage1_started is None:
        return {1: None, 2: None, 3: None}
    return {
        1: None,
        2: stage1_started + timedelta(days=settings.stage2_delay_days),
        3: stage1_started + timedelta(days=settings.stage3_delay_days),
    }
