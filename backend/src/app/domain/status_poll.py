from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.dispatch import Gateways
from app.domain.settings_service import get_settings
from app.domain.states import MessageStatus
from app.infra.clock import Clock
from app.infra.mobizon.client import STATUS_BATCH_LIMIT, SendError
from app.infra.models import Message

# Raw provider statuses observed in Mobizon docs (SMPP-style); unknown strings keep
# the message in 'sent' so a new status value never silently finalizes anything.
FINAL_STATUS_MAP: dict[str, MessageStatus] = {
    "DELIVRD": MessageStatus.delivered,
    "delivered": MessageStatus.delivered,
    "REJECTD": MessageStatus.undelivered,
    "rejected": MessageStatus.undelivered,
    "UNDELIV": MessageStatus.undelivered,
    "undelivered": MessageStatus.undelivered,
    "EXPIRED": MessageStatus.expired,
    "expired": MessageStatus.expired,
}

GIVE_UP_AFTER = timedelta(hours=48)


async def _expire_stale(db: AsyncSession, clock: Clock) -> None:
    await db.execute(
        update(Message)
        .where(
            Message.status == MessageStatus.sent.value,
            Message.sent_at < clock.now() - GIVE_UP_AFTER,
        )
        .values(status=MessageStatus.status_unknown.value, final_status_at=clock.now())
    )


async def poll_statuses_once(
    factory: async_sessionmaker[AsyncSession], gateways: Gateways, clock: Clock
) -> int:
    async with factory() as db:
        settings = await get_settings(db)
        interval = timedelta(minutes=settings.status_poll_minutes)
        await _expire_stale(db, clock)

        updated = 0
        for dry_run in (False, True):
            gateway = gateways.dry_run if dry_run else gateways.real
            rows = (
                await db.execute(
                    select(Message)
                    .where(
                        Message.status == MessageStatus.sent.value,
                        Message.is_dry_run == dry_run,
                        Message.provider_message_id.is_not(None),
                        or_(
                            Message.last_status_poll_at.is_(None),
                            Message.last_status_poll_at < clock.now() - interval,
                        ),
                    )
                    .order_by(Message.sent_at)
                    .limit(STATUS_BATCH_LIMIT)
                )
            ).scalars().all()
            if not rows:
                continue
            by_provider_id = {m.provider_message_id: m for m in rows}
            try:
                statuses = await gateway.get_statuses([m.provider_message_id or "" for m in rows])
            except SendError:
                continue
            now = clock.now()
            for message in rows:
                message.last_status_poll_at = now
            for status in statuses:
                matched = by_provider_id.get(status.provider_message_id)
                if matched is None:
                    continue
                matched.provider_status = status.raw_status
                if status.segments is not None:
                    matched.segments = status.segments
                final = FINAL_STATUS_MAP.get(status.raw_status)
                if final is not None:
                    matched.status = final.value
                    matched.final_status_at = now
                    updated += 1
        await db.commit()
        return updated
