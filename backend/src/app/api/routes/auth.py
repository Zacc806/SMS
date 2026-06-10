from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select

from app.api.deps import SESSION_COOKIE, CurrentUser, Db, client_ip, get_clock, get_config
from app.api.schemas import LoginRequest, OkOut, UserOut
from app.config import AppConfig
from app.infra.audit import record_audit
from app.infra.clock import Clock
from app.infra.models import AuthSession, User
from app.infra.security import hash_token, new_session_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Db,
    clock: Annotated[Clock, Depends(get_clock)],
    config: Annotated[AppConfig, Depends(get_config)],
) -> UserOut:
    user = (
        await db.execute(select(User).where(func.lower(User.login) == body.login.lower()))
    ).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    token = new_session_token()
    ttl = timedelta(days=config.session_ttl_days)
    db.add(AuthSession(token_hash=hash_token(token), user_id=user.id, expires_at=clock.now() + ttl))
    record_audit(
        db, user_id=user.id, action="login", entity_type="user", entity_id=str(user.id),
        ip=client_ip(request),
    )
    await db.commit()

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(ttl.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=config.env == "production",
        path="/",
    )
    return UserOut.model_validate(user, from_attributes=True)


@router.post("/logout")
async def logout(request: Request, response: Response, db: Db, user: CurrentUser) -> OkOut:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return OkOut()


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)
