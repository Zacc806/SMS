from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.quiet_hours import is_send_window
from app.domain.rendering import render_template
from app.domain.segments import sms_segments
from app.domain.settings_service import get_settings, update_settings
from app.domain.states import CampaignStatus, MessageStatus, StageStatus
from app.infra.clock import Clock
from app.infra.mobizon.client import (
    PermanentMessageError,
    RetryableSendError,
    SmsGateway,
    SystemSendError,
)
from app.infra.models import Campaign, Message, Stage, Template

BACKOFF_MINUTES = (1, 2, 4, 8, 16)
MAX_ATTEMPTS = 5


@dataclass(frozen=True)
class Gateways:
    real: SmsGateway
    dry_run: SmsGateway


async def _pick_batch(db: AsyncSession, clock: Clock, limit: int) -> list[Message]:
    stmt = (
        select(Message)
        .join(Stage, Stage.id == Message.stage_id)
        .join(Campaign, Campaign.id == Message.campaign_id)
        .where(
            Message.status == MessageStatus.queued.value,
            Message.next_attempt_at <= clock.now(),
            Stage.status == StageStatus.sending.value,
            Campaign.status == CampaignStatus.active.value,
        )
        .order_by(Message.next_attempt_at)
        .limit(limit)
        .with_for_update(of=Message, skip_locked=True)
    )
    return list((await db.execute(stmt)).scalars().all())


async def _finish_completed_stages(db: AsyncSession, clock: Clock) -> None:
    open_statuses = [
        MessageStatus.queued.value,
        MessageStatus.sending.value,
        MessageStatus.in_doubt.value,
    ]
    sending_stages = (
        await db.execute(select(Stage).where(Stage.status == StageStatus.sending.value))
    ).scalars().all()
    for stage in sending_stages:
        remaining = (
            await db.execute(
                select(Message.id)
                .where(Message.stage_id == stage.id, Message.status.in_(open_statuses))
                .limit(1)
            )
        ).scalar_one_or_none()
        if remaining is None:
            stage.status = StageStatus.done.value
            stage.finished_at = clock.now()


async def dispatch_once(
    factory: async_sessionmaker[AsyncSession],
    gateways: Gateways,
    clock: Clock,
    force_dry_run: bool,
    tick_seconds: float = 30.0,
) -> int:
    async with factory() as db:
        settings = await get_settings(db)
        if settings.sending_halted is not None:
            return 0
        if not is_send_window(clock.now(), settings.quiet_start, settings.quiet_end):
            return 0
        batch_size = max(1, int(settings.send_rate_per_minute * tick_seconds / 60))
        dry_run = settings.dry_run or force_dry_run
        gateway = gateways.dry_run if dry_run else gateways.real
        sender = settings.sender_name or None

        templates = {
            t.stage_no: t.text for t in (await db.execute(select(Template))).scalars().all()
        }
        batch = await _pick_batch(db, clock, batch_size)
        if not batch:
            await _finish_completed_stages(db, clock)
            await db.commit()
            return 0

        stage_numbers = {
            s.id: s.stage_no
            for s in (
                await db.execute(select(Stage).where(Stage.id.in_({m.stage_id for m in batch})))
            ).scalars().all()
        }
        now = clock.now()
        prepared: list[tuple[int, str]] = []
        for message in batch:
            template = templates.get(stage_numbers[message.stage_id], "")
            text = render_template(template, now)
            message.status = MessageStatus.sending.value
            message.picked_at = now
            message.text = text
            message.segments = sms_segments(text).segments
            message.is_dry_run = dry_run
            prepared.append((message.id, text))
        await db.commit()

    sent = 0
    aborted_at: int | None = None
    for index, (message_id, text) in enumerate(prepared):
        async with factory() as db:
            message = (
                await db.execute(select(Message).where(Message.id == message_id))
            ).scalar_one()
            try:
                result = await gateway.send_sms(message.phone, text, sender)
            except RetryableSendError as exc:
                message.attempts += 1
                message.last_error_code = exc.code
                message.last_error = exc.message
                if message.attempts >= MAX_ATTEMPTS:
                    message.status = MessageStatus.failed.value
                    message.final_status_at = clock.now()
                else:
                    message.status = MessageStatus.queued.value
                    backoff = BACKOFF_MINUTES[min(message.attempts, len(BACKOFF_MINUTES)) - 1]
                    message.next_attempt_at = clock.now() + timedelta(minutes=backoff)
                await db.commit()
                if exc.code == "30":
                    aborted_at = index
                    break
                continue
            except PermanentMessageError as exc:
                message.attempts += 1
                message.status = MessageStatus.failed.value
                message.final_status_at = clock.now()
                message.last_error_code = exc.code
                message.last_error = exc.message
                await db.commit()
                continue
            except SystemSendError as exc:
                message.status = MessageStatus.queued.value
                message.last_error_code = exc.code
                message.last_error = exc.message
                halted = {"reason": f"[{exc.code}] {exc.message}", "at": clock.now().isoformat()}
                await update_settings(db, {"sending_halted": halted}, None)
                await db.commit()
                aborted_at = index
                break
            message.status = MessageStatus.sent.value
            message.sent_at = clock.now()
            message.attempts += 1
            message.provider_message_id = result.provider_message_id
            message.provider_campaign_id = result.provider_campaign_id
            await db.commit()
            sent += 1

    if aborted_at is not None:
        # Messages after the abort point were marked 'sending' but never attempted —
        # revert them so they don't need crash-style reconciliation.
        untouched = [mid for mid, _text in prepared[aborted_at + 1 :]]
        if untouched:
            async with factory() as db:
                await db.execute(
                    update(Message)
                    .where(Message.id.in_(untouched), Message.status == MessageStatus.sending.value)
                    .values(status=MessageStatus.queued.value, picked_at=None)
                )
                await db.commit()

    async with factory() as db:
        await _finish_completed_stages(db, clock)
        await db.commit()
    return sent


async def launch_due_stages(
    factory: async_sessionmaker[AsyncSession], clock: Clock
) -> int:
    from app.domain.stage_service import launch_stage

    launched = 0
    async with factory() as db:
        due = (
            await db.execute(
                select(Stage)
                .join(Campaign, Campaign.id == Stage.campaign_id)
                .where(
                    Stage.status == StageStatus.scheduled.value,
                    Stage.scheduled_at <= clock.now(),
                    Campaign.status == CampaignStatus.active.value,
                )
            )
        ).scalars().all()
        for stage in due:
            await launch_stage(db, stage.campaign_id, stage.stage_no, clock)
            launched += 1
        await db.commit()
    return launched
