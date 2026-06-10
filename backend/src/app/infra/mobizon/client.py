import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

import httpx


class SendError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


class RetryableSendError(SendError):
    pass


class PermanentMessageError(SendError):
    pass


class SystemSendError(SendError):
    pass


@dataclass(frozen=True)
class SendResult:
    provider_message_id: str
    provider_campaign_id: str


@dataclass(frozen=True)
class ProviderStatus:
    provider_message_id: str
    raw_status: str
    segments: int | None


@dataclass(frozen=True)
class ProviderMessage:
    provider_message_id: str
    recipient: str


@dataclass(frozen=True)
class Balance:
    balance: str
    currency: str


class SmsGateway(Protocol):
    async def send_sms(self, recipient_e164: str, text: str, sender: str | None) -> SendResult: ...

    async def get_statuses(self, provider_ids: Sequence[str]) -> list[ProviderStatus]: ...

    async def find_recent_messages(
        self, recipient_e164: str, since: datetime
    ) -> list[ProviderMessage]: ...

    async def get_balance(self) -> Balance: ...


# Mobizon global API codes: 30 = rate limit (retryable); 1 = invalid message params.
# Unknown codes default to SYSTEM: a global halt is the safe reaction to auth/billing
# failures we cannot classify yet (the map grows after first live sends).
RETRYABLE_CODES = frozenset({30})
MESSAGE_CODES = frozenset({1})

STATUS_BATCH_LIMIT = 100


class MobizonGateway:
    def __init__(self, base_url: str, api_key: str, client: httpx.AsyncClient) -> None:
        self._base = base_url.rstrip("/")
        self._api_key = api_key
        self._client = client

    async def _call(self, module: str, method: str, data: dict[str, Any]) -> Any:
        url = f"{self._base}/service/{module}/{method}"
        params = {"output": "json", "api": "v1", "apiKey": self._api_key}
        try:
            response = await self._client.post(url, params=params, data=data, timeout=15.0)
        except httpx.HTTPError as exc:
            raise RetryableSendError("network", str(exc)) from exc
        if response.status_code >= 500:
            raise RetryableSendError("http_5xx", f"HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError as exc:
            raise SystemSendError("bad_json", response.text[:200]) from exc
        code = body.get("code")
        if code == 0 or code == 100:
            return body.get("data")
        message = str(body.get("message") or "")
        if code in RETRYABLE_CODES:
            raise RetryableSendError(str(code), message)
        if code in MESSAGE_CODES:
            raise PermanentMessageError(str(code), message)
        raise SystemSendError(str(code), message)

    async def send_sms(self, recipient_e164: str, text: str, sender: str | None) -> SendResult:
        data: dict[str, Any] = {"recipient": recipient_e164.lstrip("+"), "text": text}
        if sender:
            data["from"] = sender
        result = await self._call("Message", "SendSmsMessage", data)
        if not isinstance(result, dict) or "messageId" not in result:
            raise SystemSendError("bad_response", f"unexpected send payload: {result!r}")
        return SendResult(
            provider_message_id=str(result["messageId"]),
            provider_campaign_id=str(result.get("campaignId", "")),
        )

    async def get_statuses(self, provider_ids: Sequence[str]) -> list[ProviderStatus]:
        if len(provider_ids) > STATUS_BATCH_LIMIT:
            raise ValueError(f"GetSMSStatus accepts at most {STATUS_BATCH_LIMIT} ids")
        if not provider_ids:
            return []
        result = await self._call("Message", "GetSMSStatus", {"ids": ",".join(provider_ids)})
        if not isinstance(result, list):
            raise SystemSendError("bad_response", f"unexpected status payload: {result!r}")
        statuses: list[ProviderStatus] = []
        for item in result:
            if not isinstance(item, dict) or "id" not in item:
                continue
            seg = item.get("segNum")
            statuses.append(
                ProviderStatus(
                    provider_message_id=str(item["id"]),
                    raw_status=str(item.get("status", "")),
                    segments=int(seg) if seg is not None else None,
                )
            )
        return statuses

    async def find_recent_messages(
        self, recipient_e164: str, since: datetime
    ) -> list[ProviderMessage]:
        data = {
            "criteria[recipient]": recipient_e164.lstrip("+"),
            "criteria[createTsFrom]": since.strftime("%Y-%m-%d %H:%M:%S"),
            "pagination[pageSize]": "50",
        }
        result = await self._call("Message", "List", data)
        items = result.get("items") if isinstance(result, dict) else result
        if not isinstance(items, list):
            raise SystemSendError("bad_response", f"unexpected list payload: {result!r}")
        found: list[ProviderMessage] = []
        for item in items:
            if isinstance(item, dict) and "id" in item:
                found.append(
                    ProviderMessage(
                        provider_message_id=str(item["id"]),
                        recipient=str(item.get("recipient", "")),
                    )
                )
        return found

    async def get_balance(self) -> Balance:
        result = await self._call("User", "GetOwnBalance", {})
        if not isinstance(result, dict):
            raise SystemSendError("bad_response", f"unexpected balance payload: {result!r}")
        return Balance(balance=str(result.get("balance", "?")), currency=str(result.get("currency", "")))


class DryRunGateway:
    async def send_sms(self, recipient_e164: str, text: str, sender: str | None) -> SendResult:
        return SendResult(provider_message_id=f"dry-{uuid.uuid4().hex[:12]}", provider_campaign_id="dry")

    async def get_statuses(self, provider_ids: Sequence[str]) -> list[ProviderStatus]:
        return [
            ProviderStatus(provider_message_id=pid, raw_status="DELIVRD", segments=None)
            for pid in provider_ids
        ]

    async def find_recent_messages(
        self, recipient_e164: str, since: datetime
    ) -> list[ProviderMessage]:
        return []

    async def get_balance(self) -> Balance:
        return Balance(balance="DRY-RUN", currency="")
