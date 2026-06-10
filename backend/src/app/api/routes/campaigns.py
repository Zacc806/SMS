from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from sqlalchemy import func, select

from app.api.deps import Db, Operator, Viewer, client_ip, get_clock
from app.api.schemas import (
    CampaignCreate,
    CampaignListItem,
    CampaignOut,
    CampaignRename,
    ConfirmUploadRequest,
    ScheduleRequest,
    StageCounters,
    StageOut,
    UploadReportOut,
)
from app.domain import campaign_service, stage_service
from app.domain.errors import Invalid, NotFound
from app.domain.states import CampaignStatus, StageStatus
from app.infra.audit import record_audit
from app.infra.clock import Clock
from app.infra.excel.exporter import write_xlsx
from app.infra.models import Campaign, ListUpload, Message, Recipient, Stage, User

router = APIRouter(prefix="/campaigns", tags=["campaigns"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024

ClockDep = Annotated[Clock, Depends(get_clock)]


async def _stage_out(db: Db, stage: Stage, suggested: dict[int, datetime | None]) -> StageOut:
    recipients_count = (
        await db.execute(
            select(func.count()).select_from(Recipient).where(Recipient.stage_id == stage.id)
        )
    ).scalar_one()
    counter_rows = (
        await db.execute(
            select(Message.status, func.count())
            .where(Message.stage_id == stage.id)
            .group_by(Message.status)
        )
    ).all()
    counters_map = {status: count for status, count in counter_rows}
    counters = StageCounters(
        total=sum(counters_map.values()), **{k: v for k, v in counters_map.items()}
    )
    last_upload = (
        await db.execute(
            select(ListUpload)
            .where(ListUpload.stage_id == stage.id)
            .order_by(ListUpload.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    report = (
        UploadReportOut(**stage_service.upload_report_payload(last_upload)) if last_upload else None
    )
    suggested_at = suggested.get(stage.stage_no)
    return StageOut(
        id=stage.id,
        stage_no=stage.stage_no,
        status=StageStatus(stage.status),
        scheduled_at=stage.scheduled_at,
        started_at=stage.started_at,
        finished_at=stage.finished_at,
        recipients_count=recipients_count,
        suggested_at=suggested_at,
        last_upload=report,
        counters=counters,
    )


async def _campaign_out(db: Db, campaign: Campaign) -> CampaignOut:
    stages = (
        await db.execute(
            select(Stage).where(Stage.campaign_id == campaign.id).order_by(Stage.stage_no)
        )
    ).scalars().all()
    suggested = await stage_service.suggested_launch_times(db, campaign.id)
    return CampaignOut(
        id=campaign.id,
        name=campaign.name,
        status=CampaignStatus(campaign.status),
        created_at=campaign.created_at,
        completed_at=campaign.completed_at,
        stages=[await _stage_out(db, s, dict(suggested)) for s in stages],
    )


@router.post("", status_code=201)
async def create_campaign(
    body: CampaignCreate, request: Request, db: Db, user: Operator
) -> CampaignOut:
    campaign = await campaign_service.create_campaign(db, body.name, user.id)
    record_audit(
        db, user_id=user.id, action="campaign.create", entity_type="campaign",
        entity_id=str(campaign.id), payload={"name": body.name}, ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, campaign)


@router.get("")
async def list_campaigns(db: Db, _user: Viewer) -> list[CampaignListItem]:
    campaigns = (await db.execute(select(Campaign).order_by(Campaign.id.desc()))).scalars().all()
    items: list[CampaignListItem] = []
    for campaign in campaigns:
        stages = (
            await db.execute(
                select(Stage.stage_no, Stage.status, Stage.id)
                .where(Stage.campaign_id == campaign.id)
                .order_by(Stage.stage_no)
            )
        ).all()
        recipients_total = (
            await db.execute(
                select(func.count())
                .select_from(Recipient)
                .join(Stage, Stage.id == Recipient.stage_id)
                .where(Stage.campaign_id == campaign.id)
            )
        ).scalar_one()
        items.append(
            CampaignListItem(
                id=campaign.id,
                name=campaign.name,
                status=CampaignStatus(campaign.status),
                created_at=campaign.created_at,
                stage_statuses=[StageStatus(status) for _no, status, _id in stages],
                recipients_total=recipients_total,
            )
        )
    return items


@router.get("/{campaign_id}")
async def get_campaign(campaign_id: int, db: Db, _user: Viewer) -> CampaignOut:
    campaign = await campaign_service.get_campaign(db, campaign_id)
    return await _campaign_out(db, campaign)


@router.patch("/{campaign_id}")
async def rename_campaign(
    campaign_id: int, body: CampaignRename, request: Request, db: Db, user: Operator
) -> CampaignOut:
    campaign = await campaign_service.get_campaign(db, campaign_id)
    campaign.name = body.name
    record_audit(
        db, user_id=user.id, action="campaign.rename", entity_type="campaign",
        entity_id=str(campaign_id), payload={"name": body.name}, ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, campaign)


async def _transition_action(
    action: str, campaign_id: int, request: Request, db: Db, user: User, clock: Clock
) -> CampaignOut:
    if action == "pause":
        campaign = await campaign_service.pause_campaign(db, campaign_id)
    elif action == "resume":
        campaign = await campaign_service.resume_campaign(db, campaign_id)
    elif action == "complete":
        campaign = await campaign_service.complete_campaign(db, campaign_id, clock)
    else:
        campaign = await campaign_service.cancel_campaign(db, campaign_id, clock)
    record_audit(
        db, user_id=user.id, action=f"campaign.{action}", entity_type="campaign",
        entity_id=str(campaign_id), ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, campaign)


@router.post("/{campaign_id}/pause")
async def pause(
    campaign_id: int, request: Request, db: Db, user: Operator, clock: ClockDep
) -> CampaignOut:
    return await _transition_action("pause", campaign_id, request, db, user, clock)


@router.post("/{campaign_id}/resume")
async def resume(
    campaign_id: int, request: Request, db: Db, user: Operator, clock: ClockDep
) -> CampaignOut:
    return await _transition_action("resume", campaign_id, request, db, user, clock)


@router.post("/{campaign_id}/complete")
async def complete(
    campaign_id: int, request: Request, db: Db, user: Operator, clock: ClockDep
) -> CampaignOut:
    return await _transition_action("complete", campaign_id, request, db, user, clock)


@router.post("/{campaign_id}/cancel")
async def cancel(
    campaign_id: int, request: Request, db: Db, user: Operator, clock: ClockDep
) -> CampaignOut:
    return await _transition_action("cancel", campaign_id, request, db, user, clock)


@router.post("/{campaign_id}/stages/{stage_no}/upload")
async def upload_list(
    campaign_id: int,
    stage_no: int,
    file: UploadFile,
    request: Request,
    db: Db,
    user: Operator,
) -> UploadReportOut:
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise Invalid("Файл больше 5 МБ")
    upload = await stage_service.upload_list(
        db, campaign_id, stage_no, file.filename or "upload.xlsx", content, user.id
    )
    record_audit(
        db, user_id=user.id, action="stage.upload", entity_type="stage",
        entity_id=f"{campaign_id}/{stage_no}",
        payload={"filename": upload.filename, "valid": upload.valid_rows, "total": upload.total_rows},
        ip=client_ip(request),
    )
    await db.commit()
    return UploadReportOut(**stage_service.upload_report_payload(upload))


@router.post("/{campaign_id}/stages/{stage_no}/confirm")
async def confirm_upload(
    campaign_id: int,
    stage_no: int,
    body: ConfirmUploadRequest,
    request: Request,
    db: Db,
    user: Operator,
    clock: ClockDep,
) -> CampaignOut:
    await stage_service.confirm_upload(db, campaign_id, stage_no, body.upload_id, clock)
    record_audit(
        db, user_id=user.id, action="stage.confirm_list", entity_type="stage",
        entity_id=f"{campaign_id}/{stage_no}", payload={"upload_id": body.upload_id},
        ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, await campaign_service.get_campaign(db, campaign_id))


@router.get("/{campaign_id}/stages/{stage_no}/upload-errors.xlsx")
async def upload_errors_xlsx(
    campaign_id: int, stage_no: int, db: Db, _user: Operator
) -> Response:
    stage = await stage_service.get_stage(db, campaign_id, stage_no)
    upload = (
        await db.execute(
            select(ListUpload)
            .where(ListUpload.stage_id == stage.id)
            .order_by(ListUpload.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if upload is None:
        raise NotFound("Загрузок не было")
    errors = upload.report.get("errors", [])
    content = write_xlsx(
        ["Строка", "Телефон", "Объект", "Код", "Причина"],
        ([e["row"], e["raw_phone"], e["raw_object"], e["code"], e["message"]] for e in errors),
        title="Ошибки загрузки",
    )
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="upload-errors.xlsx"'},
    )


@router.post("/{campaign_id}/stages/{stage_no}/schedule")
async def schedule_stage(
    campaign_id: int,
    stage_no: int,
    body: ScheduleRequest,
    request: Request,
    db: Db,
    user: Operator,
    clock: ClockDep,
) -> CampaignOut:
    await stage_service.schedule_stage(db, campaign_id, stage_no, body.scheduled_at, clock)
    record_audit(
        db, user_id=user.id, action="stage.schedule", entity_type="stage",
        entity_id=f"{campaign_id}/{stage_no}",
        payload={"scheduled_at": body.scheduled_at.isoformat()}, ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, await campaign_service.get_campaign(db, campaign_id))


@router.delete("/{campaign_id}/stages/{stage_no}/schedule")
async def unschedule_stage(
    campaign_id: int, stage_no: int, request: Request, db: Db, user: Operator
) -> CampaignOut:
    await stage_service.unschedule_stage(db, campaign_id, stage_no)
    record_audit(
        db, user_id=user.id, action="stage.unschedule", entity_type="stage",
        entity_id=f"{campaign_id}/{stage_no}", ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, await campaign_service.get_campaign(db, campaign_id))


@router.post("/{campaign_id}/stages/{stage_no}/launch")
async def launch_stage(
    campaign_id: int,
    stage_no: int,
    request: Request,
    db: Db,
    user: Operator,
    clock: ClockDep,
) -> CampaignOut:
    await stage_service.launch_stage(db, campaign_id, stage_no, clock)
    record_audit(
        db, user_id=user.id, action="stage.launch", entity_type="stage",
        entity_id=f"{campaign_id}/{stage_no}", ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, await campaign_service.get_campaign(db, campaign_id))


@router.post("/{campaign_id}/stages/{stage_no}/skip")
async def skip_stage(
    campaign_id: int,
    stage_no: int,
    request: Request,
    db: Db,
    user: Operator,
    clock: ClockDep,
) -> CampaignOut:
    await stage_service.skip_stage(db, campaign_id, stage_no, clock)
    record_audit(
        db, user_id=user.id, action="stage.skip", entity_type="stage",
        entity_id=f"{campaign_id}/{stage_no}", ip=client_ip(request),
    )
    await db.commit()
    return await _campaign_out(db, await campaign_service.get_campaign(db, campaign_id))
