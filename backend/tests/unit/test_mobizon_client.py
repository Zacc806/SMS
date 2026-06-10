from datetime import UTC, datetime

import httpx
import pytest
import respx

from app.infra.mobizon.client import (
    MobizonGateway,
    PermanentMessageError,
    RetryableSendError,
    SystemSendError,
)

BASE = "https://api.test.mobizon.kz"


def gateway() -> MobizonGateway:
    return MobizonGateway(BASE, "test-key", httpx.AsyncClient())


@respx.mock
async def test_send_ok_strips_plus_and_passes_key() -> None:
    route = respx.post(f"{BASE}/service/Message/SendSmsMessage").respond(
        json={"code": 0, "data": {"messageId": "123", "campaignId": "55", "status": 2}, "message": ""}
    )
    result = await gateway().send_sms("+77071234567", "тест", "ATAMURA")
    assert result.provider_message_id == "123"
    assert result.provider_campaign_id == "55"
    request = route.calls[0].request
    assert "apiKey=test-key" in str(request.url)
    body = request.content.decode()
    assert "77071234567" in body and "%2B" not in body.split("recipient")[1][:20]


@respx.mock
async def test_rate_limit_code_30_is_retryable() -> None:
    respx.post(f"{BASE}/service/Message/SendSmsMessage").respond(
        json={"code": 30, "data": None, "message": "rate limit"}
    )
    with pytest.raises(RetryableSendError):
        await gateway().send_sms("+77071234567", "т", None)


@respx.mock
async def test_invalid_params_code_1_is_permanent() -> None:
    respx.post(f"{BASE}/service/Message/SendSmsMessage").respond(
        json={"code": 1, "data": None, "message": "bad recipient"}
    )
    with pytest.raises(PermanentMessageError):
        await gateway().send_sms("+77071234567", "т", None)


@respx.mock
async def test_unknown_code_is_system_error() -> None:
    respx.post(f"{BASE}/service/Message/SendSmsMessage").respond(
        json={"code": 4, "data": None, "message": "auth failed"}
    )
    with pytest.raises(SystemSendError):
        await gateway().send_sms("+77071234567", "т", None)


@respx.mock
async def test_network_error_is_retryable() -> None:
    respx.post(f"{BASE}/service/Message/SendSmsMessage").mock(
        side_effect=httpx.ConnectTimeout("timeout")
    )
    with pytest.raises(RetryableSendError):
        await gateway().send_sms("+77071234567", "т", None)


@respx.mock
async def test_http_5xx_is_retryable_and_bad_json_is_system() -> None:
    respx.post(f"{BASE}/service/Message/SendSmsMessage").respond(status_code=502)
    with pytest.raises(RetryableSendError):
        await gateway().send_sms("+77071234567", "т", None)

    respx.post(f"{BASE}/service/User/GetOwnBalance").respond(content=b"<html>oops</html>")
    with pytest.raises(SystemSendError):
        await gateway().get_balance()


@respx.mock
async def test_get_statuses_parses_list() -> None:
    respx.post(f"{BASE}/service/Message/GetSMSStatus").respond(
        json={
            "code": 0,
            "data": [
                {"id": "1", "status": "DELIVRD", "segNum": "2"},
                {"id": "2", "status": "ENROUTE", "segNum": None},
            ],
            "message": "",
        }
    )
    statuses = await gateway().get_statuses(["1", "2"])
    assert [(s.provider_message_id, s.raw_status, s.segments) for s in statuses] == [
        ("1", "DELIVRD", 2),
        ("2", "ENROUTE", None),
    ]


async def test_get_statuses_rejects_oversized_batch() -> None:
    with pytest.raises(ValueError, match="100"):
        await gateway().get_statuses([str(i) for i in range(101)])


async def test_get_statuses_empty_is_noop() -> None:
    assert await gateway().get_statuses([]) == []


@respx.mock
async def test_balance() -> None:
    respx.post(f"{BASE}/service/User/GetOwnBalance").respond(
        json={"code": 0, "data": {"balance": "1500.50", "currency": "KZT"}, "message": ""}
    )
    balance = await gateway().get_balance()
    assert balance.balance == "1500.50"
    assert balance.currency == "KZT"


@respx.mock
async def test_find_recent_messages() -> None:
    respx.post(f"{BASE}/service/Message/List").respond(
        json={
            "code": 0,
            "data": {"items": [{"id": "777", "recipient": "77071234567"}]},
            "message": "",
        }
    )
    found = await gateway().find_recent_messages("+77071234567", datetime(2026, 6, 10, tzinfo=UTC))
    assert found[0].provider_message_id == "777"


@respx.mock
async def test_code_100_background_task_is_success() -> None:
    respx.post(f"{BASE}/service/Message/List").respond(
        json={"code": 100, "data": {"items": []}, "message": "queued"}
    )
    assert await gateway().find_recent_messages("+77071234567", datetime(2026, 6, 1, tzinfo=UTC)) == []
