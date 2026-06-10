from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import AppConfig
from app.domain.states import Role
from app.infra.clock import Clock
from app.infra.models import AuthSession, User
from app.infra.security import hash_token

SESSION_COOKIE = "sms_session"

_ROLE_RANK = {Role.viewer: 0, Role.operator: 1, Role.admin: 2}


def get_config(request: Request) -> AppConfig:
    config: AppConfig = request.app.state.config
    return config


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


Db = Annotated[AsyncSession, Depends(get_db)]


async def current_user(
    request: Request, db: Db, clock: Annotated[Clock, Depends(get_clock)]
) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Не авторизован")
    row = (
        await db.execute(
            select(User)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(AuthSession.token_hash == hash_token(token), AuthSession.expires_at > clock.now())
        )
    ).scalar_one_or_none()
    if row is None or not row.is_active:
        raise HTTPException(status_code=401, detail="Сессия недействительна")
    return row


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(minimum: Role) -> Callable[[User], User]:
    def checker(user: CurrentUser) -> User:
        if _ROLE_RANK[Role(user.role)] < _ROLE_RANK[minimum]:
            raise HTTPException(status_code=403, detail="Недостаточно прав")
        return user

    return checker


Viewer = Annotated[User, Depends(require_role(Role.viewer))]
Operator = Annotated[User, Depends(require_role(Role.operator))]
Admin = Annotated[User, Depends(require_role(Role.admin))]


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None
