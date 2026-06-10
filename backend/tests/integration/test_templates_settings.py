from collections.abc import Awaitable, Callable

from httpx import AsyncClient

from app.domain.states import Role

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def test_templates_have_segments_and_rendered_date(make_client: MakeClient) -> None:
    viewer = await make_client(Role.viewer)
    templates = (await viewer.get("/api/v1/templates")).json()
    assert [t["stage_no"] for t in templates] == [1, 2, 3]
    stage3 = templates[2]
    assert stage3["segments_info"]["encoding"] == "UCS-2"
    assert stage3["segments_info"]["segments"] >= 2
    assert "10.07.2026" in stage3["rendered_example"]
    assert "{дата}" in stage3["text"]


async def test_template_update_admin_only(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    updated = await admin.put("/api/v1/templates/1", json={"text": "Оплатите до {дата}."})
    assert updated.status_code == 200
    assert "10.07.2026" in updated.json()["rendered_example"]

    missing = await admin.put("/api/v1/templates/9", json={"text": "x"})
    assert missing.status_code == 404


async def test_preview_counts_segments(make_client: MakeClient) -> None:
    viewer = await make_client(Role.viewer)
    preview = (await viewer.post("/api/v1/templates/preview", json={"text": "я" * 71})).json()
    assert preview["segments_info"] == {"encoding": "UCS-2", "chars": 71, "segments": 2}


async def test_settings_get_put_validation(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    settings = (await admin.get("/api/v1/settings")).json()
    assert settings["dry_run"] is True
    assert settings["stage2_delay_days"] == 7

    updated = await admin.put(
        "/api/v1/settings", json={"stage2_delay_days": 10, "quiet_start": "08:30"}
    )
    assert updated.status_code == 200
    assert updated.json()["stage2_delay_days"] == 10
    assert updated.json()["quiet_start"] == "08:30"

    bad = await admin.put("/api/v1/settings", json={"quiet_start": "25:99"})
    assert bad.status_code == 422
    too_long = await admin.put("/api/v1/settings", json={"sender_name": "X" * 12})
    assert too_long.status_code == 422


async def test_mobizon_dry_run_balance_and_test_send(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    balance = (await admin.get("/api/v1/integration/mobizon/balance")).json()
    assert balance["balance"] == "DRY-RUN"

    sent = (await admin.post("/api/v1/integration/mobizon/test-send", json={"phone": "87071234567"})).json()
    assert sent["dry_run"] is True
    assert sent["provider_message_id"].startswith("dry-")

    bad = await admin.post("/api/v1/integration/mobizon/test-send", json={"phone": "123"})
    assert bad.status_code == 422


async def test_resume_sending_clears_halt(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    response = await admin.post("/api/v1/settings/resume-sending")
    assert response.status_code == 200
    settings = (await admin.get("/api/v1/settings")).json()
    assert settings["sending_halted"] is None


async def test_healthz_public(make_client: MakeClient) -> None:
    anon = await make_client()
    health = await anon.get("/api/healthz")
    assert health.status_code == 200
    body = health.json()
    assert body["db"] is True
    assert body["status"] == "ok"
