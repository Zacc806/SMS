from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.api.deps import Db, Viewer
from app.api.schemas import OverviewCampaign, OverviewOut
from app.domain.settings_service import get_settings
from app.domain.states import CampaignStatus, MessageStatus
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


@router.get("/overview")
async def overview(request: Request, db: Db, _user: Viewer) -> OverviewOut:
    rows = (
        await db.execute(
            select(Campaign.id, Campaign.name, Campaign.status, Message.status, func.count())
            .select_from(Campaign)
            .outerjoin(Stage, Stage.campaign_id == Campaign.id)
            .outerjoin(Message, Message.stage_id == Stage.id)
            .group_by(Campaign.id, Campaign.name, Campaign.status, Message.status)
            .order_by(Campaign.id)
        )
    ).all()

    counts: dict[int, dict[str, int]] = {}
    meta: dict[int, tuple[str, str]] = {}
    for cid, name, cstatus, mstatus, count in rows:
        meta[cid] = (name, cstatus)
        bucket = counts.setdefault(cid, {})
        if mstatus is not None:
            bucket[mstatus] = bucket.get(mstatus, 0) + int(count)

    campaigns: list[OverviewCampaign] = []
    for cid in sorted(meta):
        bucket = counts.get(cid, {})
        name, cstatus = meta[cid]
        delivered = bucket.get(MessageStatus.delivered.value, 0)
        undelivered = sum(bucket.get(s, 0) for s in _UNDELIVERED)
        failed = sum(bucket.get(s, 0) for s in _FAILED)
        pending = sum(bucket.get(s, 0) for s in _PENDING)
        cancelled = bucket.get(MessageStatus.cancelled.value, 0)
        total = sum(bucket.values())
        attempted = total - cancelled
        campaigns.append(
            OverviewCampaign(
                id=cid,
                name=name,
                status=CampaignStatus(cstatus),
                total=total,
                delivered=delivered,
                undelivered=undelivered,
                failed=failed,
                pending=pending,
                cancelled=cancelled,
                delivered_pct=round(delivered * 100 / attempted, 1) if attempted else 0.0,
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
