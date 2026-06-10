from collections.abc import Awaitable, Callable
from datetime import timedelta

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select, update

from app.domain.dispatch import Gateways, dispatch_once
from app.domain.reconcile import mark_stuck_as_in_doubt, reconcile_in_doubt_once
from app.domain.settings_service import update_settings
from app.domain.states import MessageStatus, Role
from app.domain.status_poll import poll_statuses_once
from app.infra.mobizon.client import DryRunGateway, ProviderMessage, SystemSendError
from app.infra.models import Message
from tests.conftest import FakeGateway, FrozenClock, create_campaign_via_api, make_xlsx, upload_and_confirm

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def _sent_campaign(
    app: FastAPI, operator: AsyncClient, frozen_clock: FrozenClock, fake: FakeGateway, phones: list[str]
) -> int:
    factory = app.state.session_factory
    async with factory() as db:
        await update_settings(db, {"dry_run": False}, None)
        await db.commit()
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([(p, "ЖК Тест") for p in phones]))
    await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    await dispatch_once(factory, Gateways(fake, DryRunGateway()), frozen_clock, False)
    return campaign_id


async def test_poll_maps_final_statuses(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    fake = FakeGateway()
    campaign_id = await _sent_campaign(app, operator, frozen_clock, fake, ["87071110001", "87071110002"])
    fake.status_map = {"fake-1": "DELIVRD", "fake-2": "REJECTD"}
    factory = app.state.session_factory
    updated = await poll_statuses_once(factory, Gateways(fake, DryRunGateway()), frozen_clock)
    assert updated == 2
    async with factory() as db:
        statuses = set(
            (
                await db.execute(select(Message.status).where(Message.campaign_id == campaign_id))
            ).scalars()
        )
    assert statuses == {MessageStatus.delivered.value, MessageStatus.undelivered.value}


async def test_unknown_provider_status_keeps_sent(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    fake = FakeGateway()
    campaign_id = await _sent_campaign(app, operator, frozen_clock, fake, ["87071110001"])
    fake.status_map = {"fake-1": "SOME_NEW_STATUS"}
    factory = app.state.session_factory
    await poll_statuses_once(factory, Gateways(fake, DryRunGateway()), frozen_clock)
    async with factory() as db:
        message = (
            await db.execute(select(Message).where(Message.campaign_id == campaign_id))
        ).scalar_one()
    assert message.status == MessageStatus.sent.value
    assert message.provider_status == "SOME_NEW_STATUS"


async def test_stale_sent_becomes_status_unknown(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    fake = FakeGateway()
    campaign_id = await _sent_campaign(app, operator, frozen_clock, fake, ["87071110001"])
    frozen_clock.advance(timedelta(hours=49))
    factory = app.state.session_factory
    await poll_statuses_once(factory, Gateways(fake, DryRunGateway()), frozen_clock)
    async with factory() as db:
        message = (
            await db.execute(select(Message).where(Message.campaign_id == campaign_id))
        ).scalar_one()
    assert message.status == MessageStatus.status_unknown.value


async def test_dry_run_full_cycle(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([("87071110001", "ЖК Тест")]))
    await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    factory = app.state.session_factory
    fake = FakeGateway()
    gateways = Gateways(fake, DryRunGateway())
    sent = await dispatch_once(factory, gateways, frozen_clock, False)
    assert sent == 1
    assert fake.sent == []  # default settings dry_run=true -> real gateway untouched
    await poll_statuses_once(factory, gateways, frozen_clock)
    async with factory() as db:
        message = (
            await db.execute(select(Message).where(Message.campaign_id == campaign_id))
        ).scalar_one()
    assert message.is_dry_run is True
    assert message.status == MessageStatus.delivered.value
    assert message.provider_message_id is not None
    assert message.provider_message_id.startswith("dry-")


async def test_startup_reconcile_marks_in_doubt_then_adopts_or_requeues(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    fake = FakeGateway()
    campaign_id = await _sent_campaign(app, operator, frozen_clock, fake, ["87071110001", "87071110002"])
    factory = app.state.session_factory
    async with factory() as db:
        await db.execute(
            update(Message)
            .where(Message.campaign_id == campaign_id)
            .values(status=MessageStatus.sending.value, provider_message_id=None)
        )
        await db.commit()

    assert await mark_stuck_as_in_doubt(factory) == 2

    fake.found_messages = [ProviderMessage(provider_message_id="prov-77", recipient="77071110001")]
    resolved = await reconcile_in_doubt_once(factory, Gateways(fake, DryRunGateway()), frozen_clock)
    assert resolved == 2
    async with factory() as db:
        rows = (
            await db.execute(
                select(Message.phone, Message.status, Message.provider_message_id).where(
                    Message.campaign_id == campaign_id
                )
            )
        ).all()
    by_phone = {phone: (status, pid) for phone, status, pid in rows}
    assert by_phone["+77071110001"] == (MessageStatus.sent.value, "prov-77")
    assert by_phone["+77071110002"][0] == MessageStatus.queued.value


async def test_reconcile_leaves_in_doubt_when_provider_unreachable(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    fake = FakeGateway()
    campaign_id = await _sent_campaign(app, operator, frozen_clock, fake, ["87071110001"])
    factory = app.state.session_factory
    async with factory() as db:
        await db.execute(
            update(Message)
            .where(Message.campaign_id == campaign_id)
            .values(status=MessageStatus.in_doubt.value)
        )
        await db.commit()
    fake.raise_on_find = SystemSendError("net", "down")
    await reconcile_in_doubt_once(factory, Gateways(fake, DryRunGateway()), frozen_clock)
    async with factory() as db:
        status = (
            await db.execute(select(Message.status).where(Message.campaign_id == campaign_id))
        ).scalar_one()
    assert status == MessageStatus.in_doubt.value


async def test_requeue_endpoint(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    fake = FakeGateway()
    campaign_id = await _sent_campaign(app, operator, frozen_clock, fake, ["87071110001"])
    factory = app.state.session_factory
    async with factory() as db:
        message_id = (
            await db.execute(select(Message.id).where(Message.campaign_id == campaign_id))
        ).scalar_one()
        await db.execute(
            update(Message).where(Message.id == message_id).values(status=MessageStatus.failed.value)
        )
        await db.commit()
    response = await operator.post(f"/api/v1/messages/{message_id}/requeue")
    assert response.status_code == 200
    assert response.json()["status"] == "queued"

    delivered = await operator.post(f"/api/v1/messages/{message_id}/requeue")
    assert delivered.status_code == 409
