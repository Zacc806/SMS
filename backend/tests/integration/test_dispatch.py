from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.domain.dispatch import Gateways, dispatch_once, launch_due_stages
from app.domain.settings_service import get_settings, update_settings
from app.domain.states import MessageStatus, Role
from app.infra.mobizon.client import (
    DryRunGateway,
    PermanentMessageError,
    RetryableSendError,
    SystemSendError,
)
from app.infra.models import Message, Stage
from tests.conftest import FakeGateway, FrozenClock, create_campaign_via_api, make_xlsx, upload_and_confirm

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def _real_mode(app: FastAPI) -> None:
    factory = app.state.session_factory
    async with factory() as db:
        await update_settings(db, {"dry_run": False}, None)
        await db.commit()


async def _launched_campaign(
    operator: AsyncClient, phones: list[str], stage_no: int = 1
) -> int:
    campaign_id = await create_campaign_via_api(operator)
    content = make_xlsx([(p, "ЖК Тест") for p in phones])
    await upload_and_confirm(operator, campaign_id, stage_no, content)
    response = await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/{stage_no}/launch")
    assert response.status_code == 200, response.text
    return campaign_id


async def _statuses(app: FastAPI, campaign_id: int) -> list[str]:
    factory = app.state.session_factory
    async with factory() as db:
        rows = (
            await db.execute(select(Message.status).where(Message.campaign_id == campaign_id))
        ).scalars().all()
    return list(rows)


async def test_dispatch_sends_and_marks_sent(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001", "87071110002"])
    fake = FakeGateway()
    gateways = Gateways(real=fake, dry_run=DryRunGateway())

    sent = await dispatch_once(app.state.session_factory, gateways, frozen_clock, False)
    assert sent == 2
    assert len(fake.sent) == 2
    assert sorted(r for r, _t, _s in fake.sent) == ["+77071110001", "+77071110002"]
    assert set(await _statuses(app, campaign_id)) == {MessageStatus.sent.value}


async def test_stage3_text_has_deadline_date(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    await _launched_campaign(operator, ["87071110001"], stage_no=3)
    fake = FakeGateway()
    await dispatch_once(app.state.session_factory, Gateways(fake, DryRunGateway()), frozen_clock, False)
    assert len(fake.sent) == 1
    assert "10.07.2026" in fake.sent[0][1]
    assert "{дата}" not in fake.sent[0][1]


async def test_quiet_hours_defer_sending(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001"])
    # 22:30 Almaty = 17:30 UTC — outside the window
    frozen_clock.set(datetime(2026, 6, 10, 17, 30, tzinfo=UTC))
    fake = FakeGateway()
    factory = app.state.session_factory
    sent = await dispatch_once(factory, Gateways(fake, DryRunGateway()), frozen_clock, False)
    assert sent == 0
    assert fake.sent == []
    assert set(await _statuses(app, campaign_id)) == {MessageStatus.queued.value}


async def test_retryable_error_backoff_then_failed(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001"])
    fake = FakeGateway()
    fake.fail_with = RetryableSendError("network", "timeout")
    gateways = Gateways(fake, DryRunGateway())
    factory = app.state.session_factory

    for attempt in range(1, 6):
        await dispatch_once(factory, gateways, frozen_clock, False)
        async with factory() as db:
            message = (
                await db.execute(select(Message).where(Message.campaign_id == campaign_id))
            ).scalar_one()
        assert message.attempts == attempt
        if attempt < 5:
            assert message.status == MessageStatus.queued.value
            assert message.next_attempt_at is not None
            assert message.next_attempt_at > frozen_clock.now()
            frozen_clock.advance(timedelta(minutes=30))
        else:
            assert message.status == MessageStatus.failed.value


async def test_permanent_error_fails_immediately(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001"])
    fake = FakeGateway()
    fake.fail_with = PermanentMessageError("1", "invalid recipient")
    await dispatch_once(app.state.session_factory, Gateways(fake, DryRunGateway()), frozen_clock, False)
    statuses = await _statuses(app, campaign_id)
    assert statuses == [MessageStatus.failed.value]


async def test_system_error_halts_sending_globally(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001", "87071110002"])
    fake = FakeGateway()
    fake.fail_with = SystemSendError("4", "invalid api key")
    factory = app.state.session_factory
    await dispatch_once(factory, Gateways(fake, DryRunGateway()), frozen_clock, False)

    async with factory() as db:
        settings = await get_settings(db)
    assert settings.sending_halted is not None
    assert "invalid api key" in settings.sending_halted["reason"]
    assert set(await _statuses(app, campaign_id)) == {MessageStatus.queued.value}

    fake.fail_with = None
    sent = await dispatch_once(factory, Gateways(fake, DryRunGateway()), frozen_clock, False)
    assert sent == 0 and fake.sent == []


async def test_paused_campaign_not_dispatched(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001"])
    await operator.post(f"/api/v1/campaigns/{campaign_id}/pause")
    fake = FakeGateway()
    factory = app.state.session_factory
    sent = await dispatch_once(factory, Gateways(fake, DryRunGateway()), frozen_clock, False)
    assert sent == 0 and fake.sent == []


async def test_unique_constraint_blocks_double_message(
    app: FastAPI, make_client: MakeClient
) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await _launched_campaign(operator, ["87071110001"])
    factory = app.state.session_factory
    async with factory() as db:
        stage_id = (
            await db.execute(
                select(Stage.id).where(Stage.campaign_id == campaign_id, Stage.stage_no == 1)
            )
        ).scalar_one()
        db.add(
            Message(
                campaign_id=campaign_id,
                stage_id=stage_id,
                phone="+77071110001",
                object_name="ЖК Тест",
                status=MessageStatus.queued.value,
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()


async def test_scheduled_stage_launches_when_due(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([("87071110001", "ЖК Тест")]))
    response = await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/schedule",
        json={"scheduled_at": "2026-06-10T14:00:00+05:00"},
    )
    assert response.status_code == 200
    factory = app.state.session_factory
    assert await launch_due_stages(factory, frozen_clock) == 0

    frozen_clock.set(datetime(2026, 6, 10, 9, 1, tzinfo=UTC))  # 14:01 Almaty
    assert await launch_due_stages(factory, frozen_clock) == 1
    detail = (await operator.get(f"/api/v1/campaigns/{campaign_id}")).json()
    assert detail["stages"][0]["status"] == "sending"


async def test_stage_done_after_all_terminal(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _real_mode(app)
    campaign_id = await _launched_campaign(operator, ["87071110001"])
    fake = FakeGateway()
    gateways = Gateways(fake, DryRunGateway())
    factory = app.state.session_factory
    await dispatch_once(factory, gateways, frozen_clock, False)
    fake.status_map = {"fake-1": "DELIVRD"}
    from app.domain.status_poll import poll_statuses_once

    await poll_statuses_once(factory, gateways, frozen_clock)
    await dispatch_once(factory, gateways, frozen_clock, False)
    detail = (await operator.get(f"/api/v1/campaigns/{campaign_id}")).json()
    assert detail["stages"][0]["status"] == "done"
    assert detail["stages"][0]["counters"]["delivered"] == 1
