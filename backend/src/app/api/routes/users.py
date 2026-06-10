from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select

from app.api.deps import Admin, Db, client_ip
from app.api.schemas import UserCreate, UserOut, UserPatch
from app.infra.audit import record_audit
from app.infra.models import User
from app.infra.security import hash_password

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
async def list_users(db: Db, _admin: Admin) -> list[UserOut]:
    rows = (await db.execute(select(User).order_by(User.id))).scalars().all()
    return [UserOut.model_validate(u, from_attributes=True) for u in rows]


@router.post("", status_code=201)
async def create_user(body: UserCreate, request: Request, db: Db, admin: Admin) -> UserOut:
    exists = (
        await db.execute(select(User.id).where(func.lower(User.login) == body.login.lower()))
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Логин уже занят")
    user = User(
        login=body.login,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        role=body.role.value,
    )
    db.add(user)
    await db.flush()
    record_audit(
        db, user_id=admin.id, action="user.create", entity_type="user", entity_id=str(user.id),
        payload={"login": body.login, "role": body.role.value}, ip=client_ip(request),
    )
    await db.commit()
    return UserOut.model_validate(user, from_attributes=True)


@router.patch("/{user_id}")
async def patch_user(user_id: int, body: UserPatch, request: Request, db: Db, admin: Admin) -> UserOut:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    changes: dict[str, str | bool] = {}
    if body.full_name is not None:
        user.full_name = body.full_name
        changes["full_name"] = body.full_name
    if body.role is not None:
        user.role = body.role.value
        changes["role"] = body.role.value
    if body.is_active is not None:
        if user.id == admin.id and not body.is_active:
            raise HTTPException(status_code=409, detail="Нельзя деактивировать себя")
        user.is_active = body.is_active
        changes["is_active"] = body.is_active
    if body.password is not None:
        user.password_hash = hash_password(body.password)
        changes["password"] = "***"
    record_audit(
        db, user_id=admin.id, action="user.update", entity_type="user", entity_id=str(user.id),
        payload=changes, ip=client_ip(request),
    )
    await db.commit()
    return UserOut.model_validate(user, from_attributes=True)
