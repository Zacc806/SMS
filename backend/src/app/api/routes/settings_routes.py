from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.api.deps import Admin, Db, client_ip, get_clock, get_config
from app.api.schemas import (
    BalanceOut,
    OkOut,
    SettingsOut,
    SettingsPatch,
    TestSendOut,
    TestSendRequest,
)
from app.config import AppConfig
from app.domain.errors import Invalid
from app.domain.phones import normalize_kz
from app.domain.rendering import render_template
from app.domain.settings_service import get_settings, update_settings
from app.infra.audit import record_audit
from app.infra.clock import Clock
from app.infra.models import Template

router = APIRouter(tags=["settings"])


@router.get("/settings")
async def read_settings(db: Db, _admin: Admin) -> SettingsOut:
    settings = await get_settings(db)
    return SettingsOut(**settings.as_dict())


@router.put("/settings")
async def write_settings(
    body: SettingsPatch, request: Request, db: Db, admin: Admin
) -> SettingsOut:
    patch = body.model_dump(exclude_none=True)
    settings = await update_settings(db, patch, admin.id)
    record_audit(
        db, user_id=admin.id, action="settings.update", entity_type="settings", entity_id="-",
        payload=patch, ip=client_ip(request),
    )
    await db.commit()
    return SettingsOut(**settings.as_dict())


@router.post("/settings/resume-sending")
async def resume_sending(request: Request, db: Db, admin: Admin) -> OkOut:
    await update_settings(db, {"sending_halted": None}, admin.id)
    record_audit(
        db, user_id=admin.id, action="settings.resume_sending", entity_type="settings",
        entity_id="-", ip=client_ip(request),
    )
    await db.commit()
    return OkOut()


@router.get("/integration/mobizon/balance")
async def mobizon_balance(request: Request, db: Db, _admin: Admin) -> BalanceOut:
    settings = await get_settings(db)
    gateways = request.app.state.gateways
    gateway = gateways.dry_run if settings.dry_run else gateways.real
    balance = await gateway.get_balance()
    return BalanceOut(balance=balance.balance, currency=balance.currency)


@router.post("/integration/mobizon/test-send")
async def mobizon_test_send(
    body: TestSendRequest,
    request: Request,
    db: Db,
    admin: Admin,
    clock: Annotated[Clock, Depends(get_clock)],
    config: Annotated[AppConfig, Depends(get_config)],
) -> TestSendOut:
    phone = normalize_kz(body.phone)
    if phone is None:
        raise Invalid("Некорректный номер телефона")
    settings = await get_settings(db)
    dry_run = settings.dry_run or config.sms_force_dry_run
    gateways = request.app.state.gateways
    gateway = gateways.dry_run if dry_run else gateways.real
    template = (
        await db.execute(select(Template).where(Template.stage_no == 1))
    ).scalar_one()
    text = render_template(template.text, clock.now())
    result = await gateway.send_sms(phone, text, settings.sender_name or None)
    record_audit(
        db, user_id=admin.id, action="mobizon.test_send", entity_type="message",
        entity_id=result.provider_message_id, payload={"phone": phone, "dry_run": dry_run},
        ip=client_ip(request),
    )
    await db.commit()
    return TestSendOut(phone=phone, provider_message_id=result.provider_message_id, dry_run=dry_run)
