from fastapi import APIRouter, Request
from sqlalchemy import text

from app.api.schemas import HealthOut

router = APIRouter(tags=["system"])


@router.get("/healthz")
async def healthz(request: Request) -> HealthOut:
    db_ok = True
    try:
        factory = request.app.state.session_factory
        async with factory() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    worker_state = request.app.state.worker_state
    clock = request.app.state.clock
    age: float | None = None
    if worker_state.last_tick_at is not None:
        age = (clock.now() - worker_state.last_tick_at).total_seconds()
    worker_ok = not request.app.state.config.worker_enabled or (age is not None and age < 120)
    return HealthOut(status="ok" if db_ok and worker_ok else "degraded", db=db_ok,
                     worker_heartbeat_age_seconds=age)
