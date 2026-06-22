from collections.abc import Awaitable, Callable

from fastapi import FastAPI
from httpx import AsyncClient

from app.domain.dispatch import Gateways, dispatch_once
from app.domain.states import Role
from app.domain.status_poll import poll_statuses_once
from app.infra.mobizon.client import DryRunGateway
from tests.conftest import FakeGateway, FrozenClock, create_campaign_via_api, make_xlsx, upload_and_confirm

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def test_overview_aggregates_and_system_status(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    viewer = await make_client(Role.viewer)

    campaign_id = await create_campaign_via_api(operator, name="Обзорная")
    await upload_and_confirm(
        operator, campaign_id, 1, make_xlsx([("87071110001", "ЖК Аура"), ("87071110002", "ЖК Аура")])
    )
    await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    factory = app.state.session_factory
    gateways = Gateways(FakeGateway(), DryRunGateway())
    await dispatch_once(factory, gateways, frozen_clock, False)
    await poll_statuses_once(factory, gateways, frozen_clock)

    data = (await viewer.get("/api/v1/overview")).json()
    assert {"campaigns", "dry_run", "worker_ok", "send_rate_per_minute", "quiet_start"} <= data.keys()

    camp = next(c for c in data["campaigns"] if c["id"] == campaign_id)
    assert camp["total"] == 2
    assert camp["delivered"] == 2
    assert camp["delivered_pct"] == 100.0
    assert camp["status"] == "active"
    stage1 = next(s for s in camp["stages"] if s["stage_no"] == 1)
    assert stage1["delivered"] == 2
    assert stage1["status"] == "done"
    assert len(camp["stages"]) >= 1
    # dry-run default => DryRunGateway balance, no network
    assert data["balance"] in ("DRY-RUN", None) or isinstance(data["balance"], str)
