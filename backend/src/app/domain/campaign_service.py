from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import Conflict, NotFound
from app.domain.states import (
    CAMPAIGN_TRANSITIONS,
    CampaignStatus,
    MessageStatus,
    StageStatus,
    can_transition,
)
from app.infra.clock import Clock
from app.infra.models import Campaign, Message, Stage


async def create_campaign(db: AsyncSession, name: str, user_id: int | None) -> Campaign:
    campaign = Campaign(name=name, status=CampaignStatus.active.value, created_by=user_id)
    db.add(campaign)
    await db.flush()
    for stage_no in (1, 2, 3):
        db.add(Stage(campaign_id=campaign.id, stage_no=stage_no, status=StageStatus.pending.value))
    return campaign


async def get_campaign(db: AsyncSession, campaign_id: int) -> Campaign:
    campaign = (
        await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    ).scalar_one_or_none()
    if campaign is None:
        raise NotFound("Кампания не найдена")
    return campaign


def _transition(campaign: Campaign, to: CampaignStatus) -> None:
    frm = CampaignStatus(campaign.status)
    if not can_transition(CAMPAIGN_TRANSITIONS, frm, to):
        raise Conflict(f"Недопустимый переход кампании: {frm.value} → {to.value}")
    campaign.status = to.value


async def pause_campaign(db: AsyncSession, campaign_id: int) -> Campaign:
    campaign = await get_campaign(db, campaign_id)
    _transition(campaign, CampaignStatus.paused)
    return campaign


async def resume_campaign(db: AsyncSession, campaign_id: int) -> Campaign:
    campaign = await get_campaign(db, campaign_id)
    _transition(campaign, CampaignStatus.active)
    return campaign


async def complete_campaign(db: AsyncSession, campaign_id: int, clock: Clock) -> Campaign:
    campaign = await get_campaign(db, campaign_id)
    _transition(campaign, CampaignStatus.completed)
    campaign.completed_at = clock.now()
    return campaign


async def cancel_campaign(db: AsyncSession, campaign_id: int, clock: Clock) -> Campaign:
    campaign = await get_campaign(db, campaign_id)
    _transition(campaign, CampaignStatus.cancelled)
    now = clock.now()
    await db.execute(
        update(Message)
        .where(
            Message.campaign_id == campaign_id,
            Message.status.in_([MessageStatus.queued.value, MessageStatus.in_doubt.value]),
        )
        .values(status=MessageStatus.cancelled.value, final_status_at=now, last_error="campaign_cancelled")
    )
    await db.execute(
        update(Stage)
        .where(
            Stage.campaign_id == campaign_id,
            Stage.status.in_(
                [
                    StageStatus.pending.value,
                    StageStatus.list_uploaded.value,
                    StageStatus.scheduled.value,
                ]
            ),
        )
        .values(status=StageStatus.skipped.value, finished_at=now)
    )
    await db.execute(
        update(Stage)
        .where(Stage.campaign_id == campaign_id, Stage.status == StageStatus.sending.value)
        .values(status=StageStatus.done.value, finished_at=now)
    )
    return campaign
