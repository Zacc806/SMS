from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.dispatch import Gateways
from app.domain.errors import Conflict, NotFound
from app.domain.states import (
    REQUEUE_BLOCKING_CAMPAIGN,
    REQUEUEABLE,
    CampaignStatus,
    MessageStatus,
    StageStatus,
)
from app.infra.clock import Clock
from app.infra.mobizon.client import SendError
from app.infra.models import Campaign, Message, Stage

ADOPTION_WINDOW = timedelta(minutes=10)


async def mark_stuck_as_in_doubt(factory: async_sessionmaker[AsyncSession]) -> int:
    async with factory() as db:
        result = await db.execute(
            update(Message)
            .where(Message.status == MessageStatus.sending.value)
            .values(status=MessageStatus.in_doubt.value)
        )
        await db.commit()
        return int(getattr(result, "rowcount", 0) or 0)


async def reconcile_in_doubt_once(
    factory: async_sessionmaker[AsyncSession], gateways: Gateways, clock: Clock
) -> int:
    resolved = 0
    async with factory() as db:
        rows = (
            await db.execute(
                select(Message).where(Message.status == MessageStatus.in_doubt.value).limit(50)
            )
        ).scalars().all()
        for message in rows:
            gateway = gateways.dry_run if message.is_dry_run else gateways.real
            since = (message.picked_at or clock.now()) - timedelta(minutes=1)
            try:
                found = await gateway.find_recent_messages(message.phone, since)
            except SendError:
                continue
            adopted = next(iter(found), None)
            if adopted is not None:
                message.status = MessageStatus.sent.value
                message.sent_at = message.picked_at or clock.now()
                message.provider_message_id = adopted.provider_message_id
            else:
                message.status = MessageStatus.queued.value
                message.next_attempt_at = clock.now()
            resolved += 1
        await db.commit()
    return resolved


async def requeue_message(db: AsyncSession, message_id: int, clock: Clock) -> Message:
    message = (
        await db.execute(select(Message).where(Message.id == message_id))
    ).scalar_one_or_none()
    if message is None:
        raise NotFound("Сообщение не найдено")
    if MessageStatus(message.status) not in REQUEUEABLE:
        raise Conflict("Повторная отправка возможна только для failed / in_doubt / status_unknown")

    campaign = (
        await db.execute(select(Campaign).where(Campaign.id == message.campaign_id))
    ).scalar_one()
    if CampaignStatus(campaign.status) in REQUEUE_BLOCKING_CAMPAIGN:
        raise Conflict("Кампания завершена или отменена — повторная отправка невозможна")

    stage = (await db.execute(select(Stage).where(Stage.id == message.stage_id))).scalar_one()
    if StageStatus(stage.status) == StageStatus.done:
        stage.status = StageStatus.sending.value
        stage.finished_at = None

    message.status = MessageStatus.queued.value
    message.next_attempt_at = clock.now()
    message.final_status_at = None
    return message
