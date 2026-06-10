import io
from collections.abc import Awaitable, Callable

from fastapi import FastAPI
from httpx import AsyncClient
from openpyxl import load_workbook

from app.domain.dispatch import Gateways, dispatch_once
from app.domain.states import Role
from app.domain.status_poll import poll_statuses_once
from app.infra.mobizon.client import DryRunGateway
from tests.conftest import FakeGateway, FrozenClock, create_campaign_via_api, make_xlsx, upload_and_confirm

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def _delivered_campaign(
    app: FastAPI, operator: AsyncClient, frozen_clock: FrozenClock, phones: list[str]
) -> int:
    campaign_id = await create_campaign_via_api(operator, name="Отчётная")
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([(p, "ЖК Аура") for p in phones]))
    await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    factory = app.state.session_factory
    gateways = Gateways(FakeGateway(), DryRunGateway())
    await dispatch_once(factory, gateways, frozen_clock, False)  # dry_run default
    await poll_statuses_once(factory, gateways, frozen_clock)
    return campaign_id


async def test_journal_filters_and_pagination(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await _delivered_campaign(
        app, operator, frozen_clock, ["87071110001", "87071110002", "87071110003"]
    )
    page = (await operator.get("/api/v1/messages", params={"page_size": 2})).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2

    by_phone = (
        await operator.get("/api/v1/messages", params={"phone": "8 707 111 00 01"})
    ).json()
    assert by_phone["total"] == 1
    assert by_phone["items"][0]["phone"] == "+77071110001"
    assert by_phone["items"][0]["status"] == "delivered"
    assert by_phone["items"][0]["campaign_id"] == campaign_id

    none_found = (
        await operator.get("/api/v1/messages", params={"status": "failed"})
    ).json()
    assert none_found["total"] == 0


async def test_journal_export_xlsx_roundtrip(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    await _delivered_campaign(app, operator, frozen_clock, ["87071110001"])
    response = await operator.get("/api/v1/messages/export.xlsx")
    assert response.status_code == 200
    workbook = load_workbook(io.BytesIO(response.content), read_only=True)
    sheet = workbook.worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][0] == "Телефон"
    assert rows[1][0] == "+77071110001"
    assert rows[1][6] == "delivered"
    assert "Уважаемый собственник" in str(rows[1][5])


async def test_report_summary_math(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await _delivered_campaign(app, operator, frozen_clock, ["87071110001", "87071110002"])
    report = (await operator.get("/api/v1/reports/summary", params={"campaign_id": campaign_id})).json()
    stage1 = report["rows"][0]
    assert stage1["total"] == 2
    assert stage1["delivered"] == 2
    assert stage1["delivered_pct"] == 100.0
    assert report["total_delivered"] == 2


async def test_phone_history(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    viewer = await make_client(Role.viewer)
    operator = await make_client(Role.operator)
    await _delivered_campaign(app, operator, frozen_clock, ["87071110001"])
    history = (await viewer.get("/api/v1/phones/87071110001/history")).json()
    assert history["phone"] == "+77071110001"
    assert history["total_messages"] == 1
    assert history["in_stop_list"] is False

    bad = await viewer.get("/api/v1/phones/12345/history")
    assert bad.status_code == 422


async def test_stoplist_crud_and_audit(
    app: FastAPI, make_client: MakeClient, frozen_clock: FrozenClock
) -> None:
    admin = await make_client(Role.admin)
    operator = await make_client(Role.operator)
    added = await operator.post(
        "/api/v1/stop-list",
        json={"phones": ["87071230001", "+7 707 123 00 01", "garbage"], "reason": "отказ"},
    )
    assert added.status_code == 200
    assert added.json() == {"added": 1, "invalid": ["garbage"]}

    listed = (await operator.get("/api/v1/stop-list")).json()
    assert [item["phone"] for item in listed] == ["+77071230001"]

    removed = await operator.delete("/api/v1/stop-list/87071230001")
    assert removed.status_code == 200
    assert (await operator.delete("/api/v1/stop-list/87071230001")).status_code == 404

    audit = (await admin.get("/api/v1/audit-log")).json()
    actions = [item["action"] for item in audit["items"]]
    assert "stoplist.add" in actions and "stoplist.remove" in actions
    assert (await operator.get("/api/v1/audit-log")).status_code == 403
