import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from app.cli import create_admin
from app.domain.dispatch import Gateways
from app.domain.states import MessageStatus, Role
from app.infra.db import try_advisory_lock
from app.infra.mobizon.client import DryRunGateway
from app.infra.models import Message, User
from app.worker.loop import WorkerState, worker_tick
from tests.conftest import (
    TEST_DB_URL,
    FakeGateway,
    FrozenClock,
    create_campaign_via_api,
    make_xlsx,
    upload_and_confirm,
)

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def test_worker_tick_launches_dispatches_and_polls(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([("87071110001", "ЖК Тест")]))
    await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/schedule",
        json={"scheduled_at": "2026-06-10T13:00:00+05:00"},
    )
    frozen_clock.set(datetime(2026, 6, 10, 8, 30, tzinfo=UTC))  # 13:30 Almaty — past schedule
    factory = app.state.session_factory
    gateways = Gateways(FakeGateway(), DryRunGateway())

    # One tick covers the whole pipeline: scheduled launch -> dry-run send -> status poll
    await worker_tick(factory, gateways, frozen_clock, False, 30.0)
    async with factory() as db:
        message = (
            await db.execute(select(Message).where(Message.campaign_id == campaign_id))
        ).scalar_one()
    assert message.status == MessageStatus.delivered.value
    assert message.is_dry_run is True


async def test_advisory_lock_is_exclusive(app: FastAPI) -> None:
    engine = app.state.engine
    async with engine.connect() as first, engine.connect() as second:
        assert await try_advisory_lock(first) is True
        assert await try_advisory_lock(second) is False


async def test_cli_create_admin(app: FastAPI) -> None:
    os.environ["DATABASE_URL"] = TEST_DB_URL
    try:
        assert await create_admin("cli-admin", "secret-pass-1", "CLI Admin") == 0
        assert await create_admin("cli-admin", "secret-pass-1", "CLI Admin") == 1
    finally:
        del os.environ["DATABASE_URL"]
    factory = app.state.session_factory
    async with factory() as db:
        user = (
            await db.execute(select(User).where(User.login == "cli-admin"))
        ).scalar_one()
    assert user.role == "admin"
