from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.api.deps import Db, Viewer
from app.api.schemas import OverviewCampaign, OverviewOut, OverviewStage
from app.domain.settings_service import get_settings
from app.domain.states import CampaignStatus, MessageStatus, StageStatus
from app.infra.mobizon.client import SendError
from app.infra.models import Campaign, Message, Stage

router = APIRouter(tags=["overview"])

_PENDING = {
    MessageStatus.queued.value,
    MessageStatus.sending.value,
    MessageStatus.sent.value,
    MessageStatus.in_doubt.value,
}
_FAILED = {MessageStatus.failed.value, MessageStatus.status_unknown.value}
_UNDELIVERED = {MessageStatus.undelivered.value, MessageStatus.expired.value}


def _bucket(counts: dict[str, int]) -> tuple[int, int, int, int, int, int]:
    delivered = counts.get(MessageStatus.delivered.value, 0)
    undelivered = sum(counts.get(s, 0) for s in _UNDELIVERED)
    failed = sum(counts.get(s, 0) for s in _FAILED)
    pending = sum(counts.get(s, 0) for s in _PENDING)
    cancelled = counts.get(MessageStatus.cancelled.value, 0)
    total = sum(counts.values())
    return delivered, undelivered, failed, pending, cancelled, total


@router.get("/overview")
async def overview(request: Request, db: Db, _user: Viewer) -> OverviewOut:
    rows = (
        await db.execute(
            select(
                Campaign.id,
                Campaign.name,
                Campaign.status,
                Stage.stage_no,
                Stage.status,
                Message.status,
                func.count(),
            )
            .select_from(Campaign)
            .outerjoin(Stage, Stage.campaign_id == Campaign.id)
            .outerjoin(Message, Message.stage_id == Stage.id)
            .group_by(
                Campaign.id,
                Campaign.name,
                Campaign.status,
                Stage.stage_no,
                Stage.status,
                Message.status,
            )
            .order_by(Campaign.id, Stage.stage_no)
        )
    ).all()

    meta: dict[int, tuple[str, str]] = {}
    stages: dict[int, dict[int, dict[str, Any]]] = {}
    for cid, name, cstatus, stage_no, stage_status, mstatus, count in rows:
        meta[cid] = (name, cstatus)
        if stage_no is None:
            continue
        stage = stages.setdefault(cid, {}).setdefault(
            stage_no, {"status": stage_status, "counts": {}}
        )
        if mstatus is not None:
            stage["counts"][mstatus] = stage["counts"].get(mstatus, 0) + int(count)

    campaigns: list[OverviewCampaign] = []
    for cid in sorted(meta):
        name, cstatus = meta[cid]
        stage_rows: list[OverviewStage] = []
        c_counts: dict[str, int] = {}
        for stage_no in sorted(stages.get(cid, {})):
            sc = stages[cid][stage_no]
            counts: dict[str, int] = sc["counts"]
            for k, v in counts.items():
                c_counts[k] = c_counts.get(k, 0) + v
            d, u, f, p, _c, t = _bucket(counts)
            stage_rows.append(
                OverviewStage(
                    stage_no=stage_no,
                    status=StageStatus(sc["status"]),
                    total=t,
                    delivered=d,
                    undelivered=u,
                    failed=f,
                    pending=p,
                )
            )
        d, u, f, p, cancelled, total = _bucket(c_counts)
        attempted = total - cancelled
        campaigns.append(
            OverviewCampaign(
                id=cid,
                name=name,
                status=CampaignStatus(cstatus),
                total=total,
                delivered=d,
                undelivered=u,
                failed=f,
                pending=p,
                cancelled=cancelled,
                delivered_pct=round(d * 100 / attempted, 1) if attempted else 0.0,
                stages=stage_rows,
            )
        )

    settings = await get_settings(db)
    balance: str | None = None
    currency: str | None = None
    try:
        gateways = request.app.state.gateways
        gateway = gateways.dry_run if settings.dry_run else gateways.real
        result = await gateway.get_balance()
        balance, currency = result.balance, result.currency
    except SendError:
        balance, currency = None, None

    worker_state = request.app.state.worker_state
    clock = request.app.state.clock
    age: float | None = None
    if worker_state.last_tick_at is not None:
        age = (clock.now() - worker_state.last_tick_at).total_seconds()
    config = request.app.state.config
    worker_ok = not config.worker_enabled or (age is not None and age < 120)

    return OverviewOut(
        campaigns=campaigns,
        dry_run=settings.dry_run,
        sending_halted=settings.sending_halted,
        sender_name=settings.sender_name,
        send_rate_per_minute=settings.send_rate_per_minute,
        quiet_start=settings.quiet_start.strftime("%H:%M"),
        quiet_end=settings.quiet_end.strftime("%H:%M"),
        balance=balance,
        balance_currency=currency,
        worker_ok=worker_ok,
        worker_heartbeat_age_seconds=age,
    )
