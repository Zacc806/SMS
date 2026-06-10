from collections.abc import Awaitable, Callable

from httpx import AsyncClient

from app.domain.states import Role

MakeClient = Callable[..., Awaitable[AsyncClient]]


async def test_login_wrong_password(make_client: MakeClient) -> None:
    await make_client(Role.admin, login="admin-x")
    anon = await make_client()
    response = await anon.post("/api/v1/auth/login", json={"login": "admin-x", "password": "wrong-pass"})
    assert response.status_code == 401


async def test_me_requires_session(make_client: MakeClient) -> None:
    anon = await make_client()
    assert (await anon.get("/api/v1/auth/me")).status_code == 401


async def test_login_me_logout_cycle(make_client: MakeClient) -> None:
    client = await make_client(Role.operator)
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "operator"
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_viewer_cannot_mutate(make_client: MakeClient) -> None:
    viewer = await make_client(Role.viewer)
    assert (await viewer.post("/api/v1/campaigns", json={"name": "X"})).status_code == 403
    assert (await viewer.get("/api/v1/campaigns")).status_code == 200
    assert (await viewer.get("/api/v1/users")).status_code == 403
    assert (await viewer.get("/api/v1/settings")).status_code == 403


async def test_operator_cannot_admin(make_client: MakeClient) -> None:
    operator = await make_client(Role.operator)
    assert (await operator.get("/api/v1/users")).status_code == 403
    assert (await operator.put("/api/v1/templates/1", json={"text": "x"})).status_code == 403
    assert (await operator.get("/api/v1/templates")).status_code == 200


async def test_admin_creates_user_and_duplicate_409(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    body = {"login": "newoper", "password": "password123", "full_name": "Новый", "role": "operator"}
    created = await admin.post("/api/v1/users", json=body)
    assert created.status_code == 201
    assert created.json()["role"] == "operator"
    assert (await admin.post("/api/v1/users", json=body)).status_code == 409


async def test_deactivated_user_loses_access(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    operator = await make_client(Role.operator, login="op-to-disable")
    user_id = (await operator.get("/api/v1/auth/me")).json()["id"]
    patched = await admin.patch(f"/api/v1/users/{user_id}", json={"is_active": False})
    assert patched.status_code == 200
    assert (await operator.get("/api/v1/auth/me")).status_code == 401


async def test_admin_cannot_deactivate_self(make_client: MakeClient) -> None:
    admin = await make_client(Role.admin)
    user_id = (await admin.get("/api/v1/auth/me")).json()["id"]
    assert (await admin.patch(f"/api/v1/users/{user_id}", json={"is_active": False})).status_code == 409
