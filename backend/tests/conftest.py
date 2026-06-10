import io
import os
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook
from sqlalchemy import text

from app.config import AppConfig
from app.domain.seeds import TEMPLATE_TEXTS
from app.domain.states import Role
from app.infra.mobizon.client import (
    Balance,
    ProviderMessage,
    ProviderStatus,
    SendError,
    SendResult,
)
from app.infra.models import Base, Template, User
from app.infra.security import hash_password
from app.main import create_app

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://postgres:test@127.0.0.1:54329/atamura_sms_test"
)

# 2026-06-10 12:00 Almaty (UTC+5) — inside the 09:00-20:00 send window
FROZEN_NOW = datetime(2026, 6, 10, 7, 0, tzinfo=UTC)

_schema_ready = False


class FrozenClock:
    def __init__(self, start: datetime = FROZEN_NOW) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def set(self, value: datetime) -> None:
        self._now = value

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class FakeGateway:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str | None]] = []
        self.fail_with: SendError | None = None
        self.remaining_failures: int = -1
        self.status_map: dict[str, str] = {}
        self.found_messages: list[ProviderMessage] = []
        self.raise_on_find: SendError | None = None

    async def send_sms(self, recipient_e164: str, text: str, sender: str | None) -> SendResult:
        if self.fail_with is not None and self.remaining_failures != 0:
            if self.remaining_failures > 0:
                self.remaining_failures -= 1
            raise self.fail_with
        self.sent.append((recipient_e164, text, sender))
        return SendResult(provider_message_id=f"fake-{len(self.sent)}", provider_campaign_id="fc")

    async def get_statuses(self, provider_ids: Sequence[str]) -> list[ProviderStatus]:
        return [
            ProviderStatus(pid, self.status_map.get(pid, "ENROUTE"), None)
            for pid in provider_ids
            if pid in self.status_map
        ]

    async def find_recent_messages(
        self, recipient_e164: str, since: datetime
    ) -> list[ProviderMessage]:
        if self.raise_on_find is not None:
            raise self.raise_on_find
        return [m for m in self.found_messages if m.recipient == recipient_e164.lstrip("+")]

    async def get_balance(self) -> Balance:
        return Balance(balance="100.00", currency="KZT")


@pytest.fixture()
def frozen_clock() -> FrozenClock:
    return FrozenClock()


@pytest.fixture()
async def app(frozen_clock: FrozenClock) -> AsyncIterator[FastAPI]:
    global _schema_ready
    config = AppConfig(
        database_url=TEST_DB_URL, worker_enabled=False, env="test", sms_force_dry_run=False
    )
    application = create_app(config)
    async with application.router.lifespan_context(application):
        engine = application.state.engine
        if not _schema_ready:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
            _schema_ready = True
        else:
            tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
            async with engine.begin() as conn:
                await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        factory = application.state.session_factory
        async with factory() as db:
            for stage_no, template_text in TEMPLATE_TEXTS.items():
                db.add(Template(stage_no=stage_no, text=template_text))
            await db.commit()
        application.state.clock = frozen_clock
        yield application


PASSWORDS = {Role.admin: "admin-pass-123", Role.operator: "oper-pass-123", Role.viewer: "view-pass-123"}


@pytest.fixture()
async def make_client(app: FastAPI) -> AsyncIterator[Callable[..., Awaitable[AsyncClient]]]:
    clients: list[AsyncClient] = []

    async def _make(role: Role | None = None, login: str | None = None) -> AsyncClient:
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        if role is None:
            return client
        user_login = login or f"{role.value}1"
        factory = app.state.session_factory
        async with factory() as db:
            db.add(
                User(
                    login=user_login,
                    password_hash=hash_password(PASSWORDS[role]),
                    full_name=f"Test {role.value}",
                    role=role.value,
                )
            )
            await db.commit()
        response = await client.post(
            "/api/v1/auth/login", json={"login": user_login, "password": PASSWORDS[role]}
        )
        assert response.status_code == 200, response.text
        return client

    yield _make
    for client in clients:
        await client.aclose()


def make_xlsx(rows: list[tuple[Any, Any]], header: tuple[str, str] | None = None) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    if header is not None:
        sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def create_campaign_via_api(client: AsyncClient, name: str = "Июнь 2026") -> int:
    response = await client.post("/api/v1/campaigns", json={"name": name})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def upload_and_confirm(
    client: AsyncClient, campaign_id: int, stage_no: int, content: bytes
) -> dict[str, Any]:
    response = await client.post(
        f"/api/v1/campaigns/{campaign_id}/stages/{stage_no}/upload",
        files={"file": ("list.xlsx", content, "application/vnd.ms-excel")},
    )
    assert response.status_code == 200, response.text
    report: dict[str, Any] = response.json()
    confirm = await client.post(
        f"/api/v1/campaigns/{campaign_id}/stages/{stage_no}/confirm",
        json={"upload_id": report["upload_id"]},
    )
    assert confirm.status_code == 200, confirm.text
    return report
