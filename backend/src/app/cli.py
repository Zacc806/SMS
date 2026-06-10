import argparse
import asyncio
import sys

from sqlalchemy import func, select

from app.config import load_config
from app.domain.states import Role
from app.infra.db import make_engine, make_session_factory
from app.infra.models import User
from app.infra.security import hash_password


async def create_admin(login: str, password: str, full_name: str) -> int:
    config = load_config()
    engine = make_engine(config.database_url)
    factory = make_session_factory(engine)
    async with factory() as db:
        exists = (
            await db.execute(select(User.id).where(func.lower(User.login) == login.lower()))
        ).scalar_one_or_none()
        if exists is not None:
            print(f"user '{login}' already exists", file=sys.stderr)
            return 1
        db.add(
            User(
                login=login,
                password_hash=hash_password(password),
                full_name=full_name,
                role=Role.admin.value,
            )
        )
        await db.commit()
    await engine.dispose()
    print(f"admin '{login}' created")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin")
    admin.add_argument("--login", required=True)
    admin.add_argument("--password", required=True)
    admin.add_argument("--name", default="Администратор")
    args = parser.parse_args()
    if args.command == "create-admin":
        return asyncio.run(create_admin(args.login, args.password, args.name))
    return 2


if __name__ == "__main__":
    sys.exit(main())
