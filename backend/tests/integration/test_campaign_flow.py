from collections.abc import Awaitable, Callable

from httpx import AsyncClient

from app.domain.states import Role
from tests.conftest import create_campaign_via_api, make_xlsx, upload_and_confirm

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def test_create_campaign_makes_three_pending_stages(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    detail = (await operator.get(f"/api/v1/campaigns/{campaign_id}")).json()
    assert detail["status"] == "active"
    assert [s["stage_no"] for s in detail["stages"]] == [1, 2, 3]
    assert all(s["status"] == "pending" for s in detail["stages"])


async def test_upload_validation_report(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    content = make_xlsx(
        [
            ("87071234567", "ЖК Атмосфера"),
            ("+77071234567", "ЖК Атмосфера"),
            ("12345", "ЖК Атмосфера"),
            ("7011112233", "ЖК Аура"),
        ],
        header=("Телефон", "Объект"),
    )
    response = await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/upload",
        files={"file": ("debtors.xlsx", content, "application/vnd.ms-excel")},
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["total_rows"] == 4
    assert report["valid"] == 2
    assert report["invalid"] == 1
    assert report["duplicates"] == 1
    assert report["applied"] is False
    codes = {e["code"] for e in report["errors"]}
    assert codes == {"invalid_phone", "duplicate_in_file"}


async def test_confirm_replaces_recipients_and_launch_queues(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(
        operator, campaign_id, 1, make_xlsx([("87071234567", "ЖК А"), ("87071234568", "ЖК А")])
    )
    second = make_xlsx([("87071234569", "ЖК А")])
    report = await upload_and_confirm(operator, campaign_id, 1, second)
    assert report["valid"] == 1

    detail = (await operator.get(f"/api/v1/campaigns/{campaign_id}")).json()
    stage1 = detail["stages"][0]
    assert stage1["status"] == "list_uploaded"
    assert stage1["recipients_count"] == 1

    launched = await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    assert launched.status_code == 200
    stage1 = launched.json()["stages"][0]
    assert stage1["status"] == "sending"
    assert stage1["counters"]["queued"] == 1


async def test_stop_listed_numbers_get_cancelled_message(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    added = await operator.post(
        "/api/v1/stop-list", json={"phones": ["87071230000"], "reason": "отказ"}
    )
    assert added.status_code == 200 and added.json()["added"] == 1

    campaign_id = await create_campaign_via_api(operator)
    content = make_xlsx([("87071230000", "ЖК А"), ("87071234567", "ЖК А")])
    response = await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/upload",
        files={"file": ("l.xlsx", content, "application/vnd.ms-excel")},
    )
    report = response.json()
    assert report["stoplisted"] == 1
    assert report["valid"] == 1


async def test_upload_after_launch_is_conflict(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([("87071234567", "ЖК А")]))
    await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    response = await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/upload",
        files={"file": ("l.xlsx", make_xlsx([("87071234568", "ЖК А")]), "application/vnd.ms-excel")},
    )
    assert response.status_code == 409


async def test_launch_without_list_is_conflict(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    assert (
        await operator.post(f"/api/v1/campaigns/{campaign_id}/stages/1/launch")
    ).status_code == 409


async def test_stage2_fresh_list_includes_new_number(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([("87071234567", "ЖК А")]))
    report = await upload_and_confirm(
        operator, campaign_id, 2, make_xlsx([("87071234567", "ЖК А"), ("87071239999", "ЖК А")])
    )
    assert report["new_vs_previous_stage"] == 1
    assert report["valid"] == 2


async def test_pause_resume_cancel(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    assert (await operator.post(f"/api/v1/campaigns/{campaign_id}/pause")).status_code == 200
    assert (await operator.post(f"/api/v1/campaigns/{campaign_id}/pause")).status_code == 409
    assert (await operator.post(f"/api/v1/campaigns/{campaign_id}/resume")).status_code == 200
    cancelled = await operator.post(f"/api/v1/campaigns/{campaign_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert all(s["status"] == "skipped" for s in cancelled.json()["stages"])


async def test_schedule_validation(make_client: MakeClient, frozen_clock: object) -> None:
    operator = await make_client(Role.operator)
    campaign_id = await create_campaign_via_api(operator)
    await upload_and_confirm(operator, campaign_id, 1, make_xlsx([("87071234567", "ЖК А")]))
    past = await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/schedule",
        json={"scheduled_at": "2020-01-01T10:00:00+05:00"},
    )
    assert past.status_code == 422
    future = await operator.post(
        f"/api/v1/campaigns/{campaign_id}/stages/1/schedule",
        json={"scheduled_at": "2026-06-11T10:00:00+05:00"},
    )
    assert future.status_code == 200
    assert future.json()["stages"][0]["status"] == "scheduled"
    removed = await operator.delete(f"/api/v1/campaigns/{campaign_id}/stages/1/schedule")
    assert removed.status_code == 200
    assert removed.json()["stages"][0]["status"] == "list_uploaded"
