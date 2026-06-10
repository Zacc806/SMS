from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import Db, Viewer
from app.api.schemas import ReportOut, ReportRow
from app.domain.campaign_service import get_campaign
from app.domain.states import MessageStatus
from app.infra.models import Message, Stage

router = APIRouter(prefix="/reports", tags=["reports"])

_PENDING = {
    MessageStatus.queued.value,
    MessageStatus.sending.value,
    MessageStatus.sent.value,
    MessageStatus.in_doubt.value,
}
_FAILED = {MessageStatus.failed.value, MessageStatus.status_unknown.value}
_UNDELIVERED = {MessageStatus.undelivered.value, MessageStatus.expired.value}


@router.get("/summary")
async def summary(campaign_id: int, db: Db, _user: Viewer) -> ReportOut:
    campaign = await get_campaign(db, campaign_id)
    rows = (
        await db.execute(
            select(Stage.stage_no, Message.status, func.count())
            .join(Message, Message.stage_id == Stage.id)
            .where(Stage.campaign_id == campaign_id)
            .group_by(Stage.stage_no, Message.status)
            .order_by(Stage.stage_no)
        )
    ).all()

    by_stage: dict[int, dict[str, int]] = {}
    for stage_no, status, count in rows:
        by_stage.setdefault(stage_no, {})[status] = count

    report_rows: list[ReportRow] = []
    total_sent = 0
    total_delivered = 0
    for stage_no in sorted(by_stage):
        counts = by_stage[stage_no]
        delivered = counts.get(MessageStatus.delivered.value, 0)
        undelivered = sum(counts.get(s, 0) for s in _UNDELIVERED)
        failed = sum(counts.get(s, 0) for s in _FAILED)
        pending = sum(counts.get(s, 0) for s in _PENDING)
        cancelled = counts.get(MessageStatus.cancelled.value, 0)
        total = sum(counts.values())
        attempted = total - cancelled
        report_rows.append(
            ReportRow(
                stage_no=stage_no,
                total=total,
                delivered=delivered,
                undelivered=undelivered,
                failed=failed,
                pending=pending,
                delivered_pct=round(delivered * 100 / attempted, 1) if attempted else 0.0,
            )
        )
        total_sent += attempted
        total_delivered += delivered

    return ReportOut(
        campaign_id=campaign_id,
        campaign_name=campaign.name,
        rows=report_rows,
        total_sent=total_sent,
        total_delivered=total_delivered,
        delivered_pct=round(total_delivered * 100 / total_sent, 1) if total_sent else 0.0,
    )
