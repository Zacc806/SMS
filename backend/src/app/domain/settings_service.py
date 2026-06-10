from dataclasses import dataclass
from datetime import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import Invalid
from app.domain.seeds import SETTING_DEFAULTS
from app.infra.models import Setting


@dataclass(frozen=True)
class RuntimeSettings:
    stage2_delay_days: int
    stage3_delay_days: int
    quiet_start: time
    quiet_end: time
    sender_name: str
    send_rate_per_minute: int
    dry_run: bool
    sending_halted: dict[str, Any] | None
    status_poll_minutes: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage2_delay_days": self.stage2_delay_days,
            "stage3_delay_days": self.stage3_delay_days,
            "quiet_start": self.quiet_start.strftime("%H:%M"),
            "quiet_end": self.quiet_end.strftime("%H:%M"),
            "sender_name": self.sender_name,
            "send_rate_per_minute": self.send_rate_per_minute,
            "dry_run": self.dry_run,
            "sending_halted": self.sending_halted,
            "status_poll_minutes": self.status_poll_minutes,
        }


_INT_KEYS = {"stage2_delay_days", "stage3_delay_days", "send_rate_per_minute", "status_poll_minutes"}
_TIME_KEYS = {"quiet_start", "quiet_end"}


def _validate(key: str, value: Any) -> Any:
    if key in _INT_KEYS:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise Invalid(f"{key}: ожидается целое число >= 1")
        return value
    if key in _TIME_KEYS:
        if not isinstance(value, str):
            raise Invalid(f"{key}: ожидается время в формате HH:MM")
        try:
            time.fromisoformat(value)
        except ValueError as exc:
            raise Invalid(f"{key}: ожидается время в формате HH:MM") from exc
        return value
    if key == "dry_run":
        if not isinstance(value, bool):
            raise Invalid("dry_run: ожидается true/false")
        return value
    if key == "sender_name":
        if not isinstance(value, str) or len(value) > 11:
            raise Invalid("sender_name: строка до 11 символов (alpha-name)")
        return value
    if key == "sending_halted":
        if value is not None and not isinstance(value, dict):
            raise Invalid("sending_halted: объект или null")
        return value
    raise Invalid(f"Неизвестная настройка: {key}")


async def get_settings(db: AsyncSession) -> RuntimeSettings:
    rows = (await db.execute(select(Setting))).scalars().all()
    merged: dict[str, Any] = dict(SETTING_DEFAULTS)
    for row in rows:
        if row.key in merged:
            merged[row.key] = row.value.get("v")
    return RuntimeSettings(
        stage2_delay_days=merged["stage2_delay_days"],
        stage3_delay_days=merged["stage3_delay_days"],
        quiet_start=time.fromisoformat(merged["quiet_start"]),
        quiet_end=time.fromisoformat(merged["quiet_end"]),
        sender_name=merged["sender_name"] or "",
        send_rate_per_minute=merged["send_rate_per_minute"],
        dry_run=bool(merged["dry_run"]),
        sending_halted=merged["sending_halted"],
        status_poll_minutes=merged["status_poll_minutes"],
    )


async def update_settings(
    db: AsyncSession, patch: dict[str, Any], user_id: int | None
) -> RuntimeSettings:
    for key, value in patch.items():
        validated = _validate(key, value)
        stmt = pg_insert(Setting).values(key=key, value={"v": validated}, updated_by=user_id)
        stmt = stmt.on_conflict_do_update(
            index_elements=[Setting.key],
            set_={"value": {"v": validated}, "updated_by": user_id},
        )
        await db.execute(stmt)
    return await get_settings(db)
